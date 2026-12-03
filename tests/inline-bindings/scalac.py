#!/usr/bin/env python3
"""tests/inline-bindings/scalac.py --self-test
   tests/inline-bindings/scalac.py --from-records <records/scalac> <table> [--out <tsv>]
   tests/inline-bindings/scalac.py --lib-jars <table> [--scala-library <jar>]
   tests/inline-bindings/scalac.py --regenerate <table> [--scala-library <jar>] [--jobs <n>] [--out <tsv>]
scalac 3.8.4's oracle of a table gen.py wrote (<table>, e.g. out/inline-bindings/where):
tests/inline-bindings/oracle/<table>.tsv (judge.py's ORACLE_COLS, a line per cell and oracle); and scalac's library
jars, which the scalacjar build reads.

--from-records: the oracle from scalac's records of an earlier run, <records/scalac>/<oracle>/<cell>.json, read
where they are (nothing is written beside them). Their sources are to be the table's: <records/scalac>/../../src
is compared with <table>/src file by file (sha256), and any difference writes nothing. A record's commands are
dropped, and what it captured (the compile's errors, the run's output) is made placeless (common.py: the earlier
run's directory as <out>, the repository, the home directory, temporary directories). A path left after that, a
record missing, empty or cut, a record of another cell or oracle, a cell twice, a stray file, an answer not judged:
each is a problem, and with any problem nothing is written. The tsv is written only after judge.py's reader has
read it back whole: a line per cell and oracle, no problem.

--lib-jars: each cell's Lib.scala compiled by scalac for the JVM into <table>/scalac-jars/<cell>.jar (the cell's
package directory zipped); kept while the libraries' sources are the same (scalac-jars/sources.sha256). A cell scalac
refuses has no jar (its errors in scalac-jars/status.json).

--regenerate (a heavy run, scalac over every cell, only when asked): scalac's four oracles of every cell into
<table>/records/scalac/, scalac's library jars, then --from-records of them. The JVM: scalac 3.8.4's jars from the
coursier cache, as tests/java-lang-names/gen.py finds them (`java -cp <jars> dotty.tools.dotc.Main`): the
libraries, the clients against them (apart), the cells whole; each program then run by java. Scala.js: scala-cli
--js 1.22.0 offline, a fresh workspace each, as tests/modules-scalac-split.sh runs it: the libraries compiled and
jarred, then the cells in chunks of CHUNK, a chunk one program (Driver.scala) running each cell's Main in turn
between `=== <cell>` and `=== end <cell>` lines, whole and against the libraries' jar. A batch that fails in any
way, or passes its bound, is split in halves until each cell it fails on is alone: refused (its record `refused`,
with its errors) where scalac gave a diagnostic, so one cell holds up no other; no cell is found by its name in
scalac's errors, and no batch is judged by the wording of its failure. A cell alone failing with no diagnostic is
scalac or its runner failing: the cells not compiled yet fail with it. Every command is bounded.

--self-test: planted records converted (a good table whose output and errors hold the machine's paths; a path left
in, a record missing, a cell twice, a stray file, a cut record, a record of another oracle, a stray cell, an answer
not judged, sources not the table's) and planted tsvs read back (a line twice, a line missing); the batch split
over a stand-in compiler (cells refused among good ones in dotc's words and in scala-cli's, one past the bound, a
failure with no diagnostic); the driver's segments; and the commands' shapes.

Exit status: 0 when done, 1 with a problem (nothing written), 2 for a wrong command or a failed self-test.
"""
import concurrent.futures
import copy
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import common  # noqa: E402
import judge  # noqa: E402

M2 = os.path.expanduser('~/.cache/coursier/v1/https/repo1.maven.org/maven2/')
SL = M2 + 'org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar'
SCALAC = [M2 + j for j in [
    'org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar',
    'org/scala-lang/scala3-compiler_3/3.8.4/scala3-compiler_3-3.8.4.jar',
    'org/scala-lang/scala3-interfaces/3.8.4/scala3-interfaces-3.8.4.jar',
    'org/scala-lang/tasty-core_3/3.8.4/tasty-core_3-3.8.4.jar',
    'org/scala-lang/modules/scala-asm/9.9.0-scala-1/scala-asm-9.9.0-scala-1.jar',
    'org/scala-sbt/compiler-interface/1.10.7/compiler-interface-1.10.7.jar']]
BOUNDS = {'scalac': 1200, 'scala-cli': 1500, 'java': 30}
CHUNK = 100
# scalac's diagnostics as dotc prints them (`-- [E008] Not Found Error: ...`, `1 error found`) and as scala-cli
# passes them on (`[error] ./x.scala:3:5`, `Compilation failed`)
DIAGNOSTIC_RE = re.compile(r'\b\d+ errors? found\b|^-- (?:\[E\d+\] )?[\w ]*Error|^\[error\] |^Compilation failed', re.M)
DRIVER_CAP = 2000000


# ---------------------------------------------------------------- the oracle from records

def read_record(path):
    """-> (obj, None) or (None, why): the record whole, before its places are made placeless."""
    try:
        text = path.read_text(encoding='utf-8')
    except OSError as e:
        return None, 'unreadable record (%s)' % e
    if not text.strip():
        return None, 'empty record'
    try:
        obj = json.loads(text)
    except ValueError:
        return None, 'cut record (not whole JSON)'
    if not isinstance(obj, dict) or obj.get('end') != 'END':
        return None, 'cut record (no end mark)'
    return obj, None


def without_cmd(obj):
    if isinstance(obj, dict):
        return {k: without_cmd(v) for k, v in obj.items() if k != 'cmd'}
    if isinstance(obj, list):
        return [without_cmd(v) for v in obj]
    return obj


def convert(recdir, table):
    """-> (manifest, scalac {(cell, oracle): record}, problems)."""
    recdir, table = pathlib.Path(recdir), pathlib.Path(table)
    manifest = json.loads((table / 'manifest.json').read_text(encoding='utf-8'))
    manifest.setdefault('table', table.name)
    cells = {c['id'] for c in manifest['cells']}
    problems = []
    old_src, new_src = recdir.parent.parent / 'src', table / 'src'
    if recdir.resolve() != (table / 'records' / 'scalac').resolve():
        a, b = common.tree_shas(old_src), common.tree_shas(new_src)
        differ = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if not a or differ:
            problems.append('sources differ from the table\'s: %d files (%s)' % (
                len(differ) if a else len(b), ', '.join(differ[:5]) if a else 'no sources beside the records'))
    places = common.Places(recdir.parent.parent)
    scalac, seen = {}, {}
    for o in manifest['oracles']:
        d = recdir / o
        if not d.is_dir():
            problems.append('no records of the oracle %s' % o)
            continue
        for p in sorted(d.iterdir()):
            if not p.name.endswith('.json'):
                problems.append('stray file: %s/%s' % (o, p.name))
                continue
            obj, why = read_record(p)
            if obj is None:
                problems.append('%s: %s/%s' % (why, o, p.name))
                continue
            cell = obj.get('cell')
            if (cell, o) in seen:
                problems.append('a cell twice: %s %s (%s and %s)' % (cell, o, seen[(cell, o)], p.name))
                scalac.pop((cell, o), None)
                continue
            seen[(cell, o)] = p.name
            if obj.get('oracle') != o or p.name != '%s.json' % cell:
                problems.append('a record of another cell or oracle: %s/%s names %r %r' % (o, p.name, cell,
                                                                                         obj.get('oracle')))
                continue
            if cell not in cells:
                problems.append('stray record: %s/%s (cell not in the manifest)' % (o, p.name))
                continue
            obj = places.scrub(without_cmd(obj))
            left = common.leftover(obj)
            if left:
                problems.append('a path left in: %s/%s (%s)' % (o, p.name, left))
                continue
            scalac[(cell, o)] = obj
    for c in manifest['cells']:
        for o in manifest['oracles']:
            if (c['id'], o) not in seen:
                problems.append('record missing: %s %s' % (c['id'], o))
    return manifest, scalac, problems


def read_back(text, manifest):
    """judge.py's reader over the tsv's text -> problems, a line per cell and oracle checked."""
    with tempfile.TemporaryDirectory(prefix='inline-bindings-oracle.') as tmp:
        p = pathlib.Path(tmp) / 'oracle.tsv'
        p.write_text(text, encoding='utf-8')
        got, problems = judge.read_oracle_tsv(p, manifest)
    for c in manifest['cells']:
        for o in manifest['oracles']:
            v = got.get((c['id'], o))
            if not (isinstance(v, tuple) and v[0] == 'ORACLE'):
                problems.append('read back without its line: %s %s' % (c['id'], o))
    return problems


def from_records(recdir, table, out):
    manifest, scalac, problems = convert(recdir, table)
    text, more = judge.oracle_tsv(manifest, scalac)
    problems += more
    if not problems:
        problems += read_back(text, manifest)
    if problems:
        print('scalac.py: %s: %d problems, nothing written' % (manifest['table'], len(problems)))
        for p in problems[:60]:
            print('  ' + p)
        if len(problems) > 60:
            print('  ... %d more' % (len(problems) - 60))
        return 1
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + '.part')
    part.write_text(text, encoding='utf-8')
    os.replace(part, out)
    kinds = {}
    for line in text.splitlines()[1:]:
        f = line.split('\t')
        k = f[3] if f[2] == 'answer' else 'refuses'
        kinds[k] = kinds.get(k, 0) + 1
    print('scalac.py: %s: %d lines (%d cells, %d oracles), %d bytes; %s' % (
        manifest['table'], len(text.splitlines()) - 1, len(manifest['cells']), len(manifest['oracles']), len(text),
        ', '.join('%s %d' % kv for kv in sorted(kinds.items()))))
    return 0


# ---------------------------------------------------------------- scalac itself

def split_compile(cells, compile_fn, log, on_ok=None):
    """Compiles cells as one batch; a batch that fails in any way, or passes its bound, is split in halves until each
    cell it fails on is alone -> {cell: {'status': ok | refused | timeout | failed, 'errors': text}}. A cell alone is
    refused where scalac gave a diagnostic (DIAGNOSTIC_RE), else failed; a cell alone failing with no diagnostic is
    scalac or its runner failing, and every cell not compiled yet is failed with it (no more splitting).
    compile_fn(cells) -> a step (rc, stdout, stderr, timeout); on_ok(cells, step) for each batch compiled."""
    status, todo = {}, [list(cells)]
    while todo:
        cs = todo.pop()
        if not cs:
            continue
        s = compile_fn(cs)
        log.append(s)
        text = s['stdout'] + '\n' + s['stderr']
        if s['rc'] == 0 and not s['timeout']:
            for c in cs:
                status[c] = {'status': 'ok', 'errors': ''}
            if on_ok:
                on_ok(cs, s)
        elif len(cs) > 1:
            h = len(cs) // 2
            todo += [cs[h:], cs[:h]]
        elif s['timeout']:
            status[cs[0]] = {'status': 'timeout', 'errors': text[-3000:]}
        elif DIAGNOSTIC_RE.search(text):
            status[cs[0]] = {'status': 'refused', 'errors': text[-3000:]}
        else:
            for c in cs + [c for rest in todo for c in rest]:
                status[c] = {'status': 'failed', 'errors': text[-3000:]}
            todo = []
    return status


class Scalac:
    def __init__(self, table, sl=SL, jobs=4):
        self.table = pathlib.Path(table).resolve()
        self.manifest = json.loads((self.table / 'manifest.json').read_text(encoding='utf-8'))
        self.sl, self.jobs = os.path.abspath(sl), jobs
        self.places = common.Places(self.table)
        self.build = self.table / 'build' / 'scalac'
        self.tmp = self.build / 'temp'
        self.env = dict(os.environ, COURSIER_MODE='offline', TMPDIR=str(self.tmp))
        self.cells = [c['id'] for c in self.manifest['cells']]

    def rel(self, p):
        return os.path.relpath(str(p), str(self.table))

    def step(self, name, cmd, bound, limit=common.CAP):
        rc, out, err, timed, secs = common.bounded(cmd, self.table, self.env, BOUNDS[bound])
        out, out_cut = common.cap(self.places.text(out), limit)
        err, err_cut = common.cap(self.places.text(err))
        shown = [self.places.text(str(c).replace(self.sl, '<scala-library>')) for c in cmd]
        return {'name': name, 'cmd': shown, 'rc': rc, 'stdout': out, 'stderr': err, 'timeout': timed,
                'stdout_truncated': out_cut, 'stderr_truncated': err_cut, 'secs': secs}

    def src(self, c, f):
        return self.rel(self.table / 'src' / c / f)

    def jvm_cmd(self, cp, out, files):
        return common.java('java', '-Djava.io.tmpdir=' + self.rel(self.tmp), '-Xss16m', '-cp', os.pathsep.join(SCALAC),
                           'dotty.tools.dotc.Main', '-classpath', cp, '-d', self.rel(out)) + files

    def scala_cli(self, verb, ws, files, extra):
        return ['scala-cli', '--power', verb, *common.scala_cli_jvm(verb), '-S', '3.8.4', '--jvm', 'system',
                '--server=false', '--offline', '-q', '--workspace', self.rel(ws), '--js', '--js-version', '1.22.0'] + \
            extra + files

    def jvm(self, log):
        """scalac's JVM builds: libs, apart, whole -> {mode: {cell: status}}."""
        libs, apart, whole = (common.fresh(self.build / m, self.table) for m in ('libs', 'apart', 'whole'))
        st_lib = split_compile(self.cells, lambda cs: self.step(
            'scalac-libs', self.jvm_cmd(self.sl, libs, [self.src(c, 'Lib.scala') for c in cs]), 'scalac'), log)
        ok = [c for c in self.cells if st_lib[c]['status'] == 'ok']
        st_apart = split_compile(ok, lambda cs: self.step(
            'scalac-apart', self.jvm_cmd(os.pathsep.join([self.sl, self.rel(libs)]), apart,
                                         [self.src(c, 'Main.scala') for c in cs]), 'scalac'), log)
        for c in self.cells:
            st_apart.setdefault(c, st_lib[c])
        st_whole = split_compile(self.cells, lambda cs: self.step(
            'scalac-whole', self.jvm_cmd(self.sl, whole, [self.src(c, f) for c in cs for f in ('Lib.scala', 'Main.scala')]),
            'scalac'), log)
        return {'lib': st_lib, 'apart': st_apart, 'whole': st_whole}

    def lib_jars(self, st_lib):
        jars = common.fresh(self.table / 'scalac-jars', self.table)
        for c in self.cells:
            if st_lib[c]['status'] == 'ok' and (self.build / 'libs' / c).is_dir():
                common.zip_dir(self.build / 'libs' / c, jars / (c + '.jar'), base=self.build / 'libs')
        (jars / 'status.json').write_text(json.dumps({c: st_lib[c] for c in self.cells}, indent=1) + '\n')
        (jars / 'sources.sha256').write_text(self.lib_stamp() + '\n')
        return sum(1 for c in self.cells if (jars / (c + '.jar')).is_file())

    def lib_stamp(self):
        h = hashlib.sha256()
        for c in self.cells:
            h.update(c.encode() + b'\0' + (self.table / 'src' / c / 'Lib.scala').read_bytes() + b'\0')
        return h.hexdigest()

    def only_lib_jars(self):
        stamp = self.table / 'scalac-jars' / 'sources.sha256'
        if stamp.is_file() and stamp.read_text().strip() == self.lib_stamp():
            print('scalac.py: %s: scalac\'s library jars kept (their sources are the same)' % self.manifest['table'])
            return 0
        self.tmp.mkdir(parents=True, exist_ok=True)
        libs = common.fresh(self.build / 'libs', self.table)
        log = []
        st = split_compile(self.cells, lambda cs: self.step(
            'scalac-libs', self.jvm_cmd(self.sl, libs, [self.src(c, 'Lib.scala') for c in cs]), 'scalac'), log)
        n = self.lib_jars(st)
        print('scalac.py: %s: %d library jars of %d cells' % (self.manifest['table'], n, len(self.cells)))
        return 0 if n == len(self.cells) else 1

    def jvm_runs(self, state):
        def one(c):
            for mode, out, cp in (('whole', 'whole', []), ('apart', 'apart', ['libs'])):
                comp = state[mode][c]
                run = None
                if comp['status'] == 'ok':
                    path = os.pathsep.join([self.rel(self.build / out)] + [self.rel(self.build / x) for x in cp] +
                                           [self.sl])
                    run = self.step('run', common.java('java', '-Djava.io.tmpdir=' + self.rel(self.tmp), '-cp', path,
                                                       c + '.Main'), 'java')
                    run['kind'] = 'jvm'
                common.write_record(self.table / 'records' / 'scalac' / ('jvm-' + mode) / (c + '.json'),
                                    {'who': 'scalac', 'cell': c, 'oracle': 'jvm-' + mode, 'compile': comp, 'run': run})
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.jobs) as pool:
            list(pool.map(one, self.cells))

    def sjs(self, log):
        sj = common.fresh(self.build / 'sjs', self.table)
        parts = []

        def lib_batch(cs):
            n = len(parts)
            ws, out = common.fresh(sj / ('lib-ws-%d' % n), self.table), common.fresh(sj / ('lib-out-%d' % n), self.table)
            parts.append(out)
            return self.step('sjs-lib', self.scala_cli('compile', ws, [self.src(c, 'Lib.scala') for c in cs],
                                                       ['--compilation-output', self.rel(out)]), 'scala-cli')
        st_lib = split_compile(self.cells, lib_batch, log)
        lib = common.fresh(sj / 'lib', self.table)
        for out in parts:
            for p in sorted(out.rglob('*')):
                if p.is_file() and p.relative_to(out).parts[0] in st_lib and st_lib[p.relative_to(out).parts[0]][
                        'status'] == 'ok':
                    dest = lib / p.relative_to(out)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(p.read_bytes())
        jar = sj / 'lib.jar'
        common.zip_dir(lib, jar)
        for mode in ('whole', 'apart'):
            base = self.cells if mode == 'whole' else [c for c in self.cells if st_lib[c]['status'] == 'ok']
            segs = {}

            def run_batch(cs, mode=mode):
                n = len(log)
                ws = common.fresh(sj / ('%s-ws-%d' % (mode, n)), self.table)
                drv = sj / ('%s-driver-%d' % (mode, n)) / 'Driver.scala'
                drv.parent.mkdir(parents=True)
                drv.write_text(driver_source(cs))
                files = ([self.src(c, 'Lib.scala') for c in cs] if mode == 'whole' else []) + \
                    [self.src(c, 'Main.scala') for c in cs] + [self.rel(drv)]
                extra = (['--classpath', self.rel(jar)] if mode == 'apart' else []) + ['--main-class', 'drv.Driver']
                return self.step('sjs-' + mode, self.scala_cli('run', ws, files, extra), 'scala-cli', DRIVER_CAP)

            def keep(cs, s):
                found = segments(s['stdout'])
                for c in cs:
                    segs[c] = (found.get(c), s)
            status = {}
            for i in range(0, len(base), CHUNK):
                status.update(split_compile(base[i:i + CHUNK], run_batch, log, on_ok=keep))
            for c in self.cells:
                comp = status.get(c) if mode == 'whole' or st_lib[c]['status'] == 'ok' else st_lib[c]
                run = None
                if comp['status'] == 'ok':
                    seg, s = segs[c]
                    common_run = {'kind': 'driver', 'driver_rc': s['rc'], 'driver_timeout': s['timeout'],
                                  'stdout_truncated': s['stdout_truncated'], 'stderr_truncated': False, 'stderr': ''}
                    if seg is None:
                        run = dict(common_run, segment='missing', rc=None, timeout=s['timeout'], stdout='')
                    else:
                        lines, complete, err = seg
                        run = dict(common_run, segment='complete' if complete else 'cut', rc=0, timeout=False,
                                   stdout='\n'.join(lines) + ('\n' if lines else ''),
                                   stderr='\n'.join(err) + ('\n' if err else ''))
                common.write_record(self.table / 'records' / 'scalac' / ('sjs-' + mode) / (c + '.json'),
                                    {'who': 'scalac', 'cell': c, 'oracle': 'sjs-' + mode, 'compile': comp, 'run': run})

    def regenerate(self, out):
        for p in SCALAC:
            if not os.path.isfile(p):
                print('scalac.py: scalac 3.8.4 is not in the coursier cache (%s)' % os.path.basename(p))
                return 1
        rec = self.table / 'records' / 'scalac'
        if rec.exists():
            common.remove_under(rec, self.table)
        self.tmp.mkdir(parents=True, exist_ok=True)
        log = []
        state = self.jvm(log)
        n = self.lib_jars(state['lib'])
        self.jvm_runs(state)
        self.sjs(log)
        common.write_record(rec / 'log.json', {'steps': log})
        print('scalac.py: %s: scalac\'s records written, %d library jars' % (self.manifest['table'], n))
        return from_records(rec, self.table, out)


# A line of a program's standard error inside the driver's segment: the driver catches each program's System.err and
# Console.err apart and writes it after the program's output, each line under this mark (judge.py compares it).
STDERR_MARK = '%%% stderr: '


def driver_source(cells, entry='Main'):
    lines = ['package drv', '', 'object Driver:', '  def run(id: String, body: => Unit): Unit =',
             '    println("=== " + id)',
             '    val err = new java.io.ByteArrayOutputStream()',
             '    val saved = System.err',
             '    val ps = new java.io.PrintStream(err, true)',
             '    System.setErr(ps)',
             '    try Console.withErr(ps)(body)',
             '    catch case e: Throwable => println("THREW " + e.getClass.getName + ": " + String.valueOf(e.getMessage))',
             '    finally System.setErr(saved)',
             '    ps.flush()',
             '    for ln <- err.toString.split("\\n") if ln.nonEmpty do println("%s" + ln)' % STDERR_MARK,
             '    println("=== end " + id)', '', '  def main(args: Array[String]): Unit =']
    for c in cells:
        lines.append('    run("%s", %s.%s.main(args))' % (c, c, entry))
    return '\n'.join(lines) + '\n'


def segments(stdout):
    """The driver's output -> {cell: (lines, complete, stderr lines)}: a program's own output lines, byte for byte, and
    its standard error's, the lines under STDERR_MARK."""
    segs, cur, buf, err = {}, None, [], []
    for line in (stdout[:-1] if stdout.endswith('\n') else stdout).split('\n'):
        if line.startswith('=== end '):
            if cur == line[len('=== end '):]:
                segs[cur] = (buf, True, err)
            cur, buf, err = None, [], []
        elif line.startswith('=== '):
            if cur is not None:
                segs[cur] = (buf, False, err)
            cur, buf, err = line[4:], [], []
        elif cur is not None and line.startswith(STDERR_MARK):
            err.append(line[len(STDERR_MARK):])
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        segs[cur] = (buf, False, err)
    return segs


# ---------------------------------------------------------------- self-test

GOOD = 'start\ninit H\ninit O\n42\nend\n'
ORACLES = ['jvm-whole', 'jvm-apart', 'sjs-whole', 'sjs-apart']


def planted_run(tmp, name, cells):
    """An earlier run's directory and a table of gen.py's beside it, the same sources, good records."""
    old, table = tmp / name / 'old', tmp / name / 'out' / 'table'
    man = {'cells': [{'id': c, 'recv': '-', 'obj': '-', 'body': '-'} for c in cells], 'builds': ['whole', 'products'],
           'targets': ['jvm', 'js', 'interp'], 'oracles': ORACLES, 'binaries': ['teq'], 'table': name}
    for root in (old, table):
        for c in cells:
            (root / 'src' / c).mkdir(parents=True)
            for f in ('Lib.scala', 'Main.scala'):
                (root / 'src' / c / f).write_text('package %s\n// %s\n' % (c, f))
    (table / 'manifest.json').write_text(json.dumps(man))
    for c in cells:
        for o in ORACLES:
            run = {'kind': 'driver', 'stdout': GOOD, 'rc': 0, 'timeout': False, 'segment': 'complete', 'driver_rc': 0,
                   'driver_timeout': False, 'stdout_truncated': False, 'stderr_truncated': False, 'stderr': ''} \
                if o.startswith('sjs') else \
                {'name': 'run', 'kind': 'jvm', 'cmd': ['/ho' + 'me/someone/jdk/bin/java', '-cp',
                                                       str(old / 'build' / 'whole') + ':' + SL, c + '.Main'],
                 'rc': 0, 'stdout': GOOD, 'stderr': '',
                 'timeout': False, 'stdout_truncated': False, 'stderr_truncated': False}
            common.write_record(old / 'records' / 'scalac' / o / (c + '.json'),
                                {'who': 'scalac', 'cell': c, 'oracle': o, 'compile': {'status': 'ok', 'errors': ''},
                                 'run': run})
    return old / 'records' / 'scalac', table


def edit(recdir, o, c, f):
    p = recdir / o / (c + '.json')
    obj = json.loads(p.read_text())
    f(obj)
    p.write_text(json.dumps(obj))


def conversion_cases(tmp, wrong):
    cells = ['sc_a', 'sc_b', 'sc_c']
    # the good table: a machine's paths in its output and its errors made placeless, its commands dropped
    recdir, table = planted_run(tmp, 'good', cells)
    old = recdir.parent.parent
    home = os.path.expanduser('~')
    edit(recdir, 'jvm-whole', 'sc_b', lambda o: o['run'].update(
        rc=1, stdout='start\n' + str(old) + '/build/x\n', stderr='Exception in thread "main" java.lang.'
        'NullPointerException at ' + home + '/y and ' + '/tm' + 'p/z\n'))
    edit(recdir, 'sjs-apart', 'sc_c', lambda o: o.update(compile={'status': 'refused', 'errors': '-- Error: ' + str(old) +
                                                                  '/src/sc_c/Main.scala:3:3 bad\n1 error found'},
                                                         run=None))
    out = tmp / 'good' / 'oracle.tsv'
    rc, _printed = quiet(from_records, recdir, table, out)
    text = out.read_text() if out.is_file() else ''
    bad = [] if rc == 0 else ['rc %s' % rc]
    for want in ['sc_b\tjvm-whole\tanswer\tthrew NPE\t["start", "<out>/build/x"]\t[]',
                 'sc_c\tsjs-apart\trefuses\t-- Error: <out>/src/sc_c/Main.scala:3:3 bad\t[]\t[]']:
        if want not in text.splitlines():
            bad.append('no line %r' % want)
    if common.MACHINE_RE.search(text) or 'java' in text or len(text.splitlines()) != 1 + len(cells) * len(ORACLES):
        bad.append('a path, a command or a line too many or too few')
    if bad:
        wrong.append(('conversion-good', bad))
    # each planted fault: its problem named, nothing written
    faults = [
        ('path-left-in', 'a path left in', lambda r, t: edit(r, 'jvm-apart', 'sc_a', lambda o: o['run'].update(
            stdout='start\n' + '/ho' + 'me/someone/x\n'))),
        ('cell-missing', 'record missing: sc_b sjs-whole', lambda r, t: (r / 'sjs-whole' / 'sc_b.json').unlink()),
        ('cell-twice', 'a cell twice', lambda r, t: (r / 'jvm-whole' / 'sc_a-copy.json').write_text(
            (r / 'jvm-whole' / 'sc_a.json').read_text())),
        ('stray-file', 'stray file', lambda r, t: (r / 'sjs-apart' / 'notes.txt').write_text('x')),
        ('cut-record', 'cut record', lambda r, t: (r / 'jvm-apart' / 'sc_c.json').write_text(
            (r / 'jvm-apart' / 'sc_c.json').read_text()[:80])),
        ('another-oracle', 'a record of another cell or oracle', lambda r, t: edit(
            r, 'sjs-whole', 'sc_a', lambda o: o.update(oracle='sjs-apart'))),
        ('stray-cell', 'stray record', lambda r, t: common.write_record(
            r / 'jvm-whole' / 'sc_zz.json', {'who': 'scalac', 'cell': 'sc_zz', 'oracle': 'jvm-whole'})),
        ('not-judged', 'oracle not written', lambda r, t: edit(r, 'jvm-whole', 'sc_c', lambda o: o['run'].update(
            timeout=True, rc=124))),
        ('sources-differ', 'sources differ', lambda r, t: (t / 'src' / 'sc_b' / 'Main.scala').write_text('changed\n')),
    ]
    for name, problem, plant in faults:
        recdir, table = planted_run(tmp, name, cells)
        plant(recdir, table)
        out = tmp / name / 'oracle.tsv'
        rc, printed = quiet(from_records, recdir, table, out)
        if rc != 1 or out.exists() or problem not in printed:
            wrong.append(('conversion-' + name, ['rc %s, written %s, printed %r' % (rc, out.exists(), printed[:300])]))
    # the read back: a line twice, a line missing
    recdir, table = planted_run(tmp, 'read-back', cells)
    manifest, scalac, _p = convert(recdir, table)
    text, _p = judge.oracle_tsv(manifest, scalac)
    lines = text.splitlines()
    twice = read_back('\n'.join(lines + [lines[2]]) + '\n', manifest)
    gone = read_back('\n'.join(lines[:3] + lines[4:]) + '\n', manifest)
    if read_back(text, manifest) or not any('duplicated oracle line' in p for p in twice) or \
            not any('read back without its line' in p for p in gone):
        wrong.append(('read-back', ['twice %s; gone %s' % (twice, gone)]))
    return 1 + len(faults) + 1


class Lines:
    def __init__(self, into):
        self.into = into

    def write(self, s):
        self.into.append(s)

    def flush(self):
        pass


def quiet(fn, *args):
    """-> (what fn returns, what it printed)"""
    lines, real = [], sys.stdout
    try:
        sys.stdout = Lines(lines)
        return fn(*args), ''.join(lines)
    finally:
        sys.stdout = real


def split_cases(wrong):
    cells = ['c%d' % i for i in range(10)]
    calls = []

    def fake(refused, hang, rc_other=None, said='-- Error: src/%s/Main.scala:3:3\n1 error found\n'):
        def compile_fn(cs):
            calls.append(list(cs))
            if rc_other is not None:
                return {'rc': rc_other, 'stdout': '', 'stderr': 'cannot run java', 'timeout': False}
            if any(c in refused for c in cs):
                return {'rc': 1, 'stdout': said % [c for c in cs if c in refused][0], 'stderr': '', 'timeout': False}
            if any(c in hang for c in cs):
                return {'rc': 124, 'stdout': '', 'stderr': '', 'timeout': True}
            return {'rc': 0, 'stdout': '', 'stderr': '', 'timeout': False}
        return compile_fn
    want = {c: 'refused' if c in ('c3', 'c7') else 'timeout' if c == 'c5' else 'ok' for c in cells}
    for name, said in (('split-dotc', '-- [E008] Not Found Error: src/%s/Main.scala:3:3\n1 error found\n'),
                       ('split-scala-cli', '[error] ./src/%s/Main.scala:3:5\n[error] Not found: x\nCompilation failed\n')):
        compiled = []
        st = split_compile(cells, fake({'c3', 'c7'}, {'c5'}, said=said), [], on_ok=lambda cs, s: compiled.extend(cs))
        if {c: v['status'] for c, v in st.items()} != want or \
                sorted(compiled) != sorted(c for c in cells if want[c] == 'ok'):
            wrong.append((name, ['got %s' % {c: v['status'] for c, v in st.items()}]))
    calls.clear()
    st = split_compile(cells, fake(set(), set(), rc_other=127), [])
    if len(calls) > 5 or sorted(st) != cells or {v['status'] for v in st.values()} != {'failed'}:
        wrong.append(('split-no-diagnostic', ['%d calls, %s' % (len(calls), {c: v['status'] for c, v in st.items()})]))
    segs = segments('=== a\n1\n=== end a\n=== b\n2\n=== c\n3\n')
    if segs != {'a': (['1'], True, []), 'b': (['2'], False, []), 'c': (['3'], False, [])}:
        wrong.append(('segments', [str(segs)]))
    # a program's stderr under its mark, kept apart from its output; trailing spaces kept
    segs = segments('=== a\n1  \n%serr:40\n=== end a\n' % STDERR_MARK)
    if segs != {'a': (['1  '], True, ['err:40'])}:
        wrong.append(('segments-stderr', [str(segs)]))
    return 4


def shape_cases(tmp, wrong):
    _r, table = planted_run(tmp, 'shapes', ['sc_a'])
    s = Scalac(table)
    jvm = s.jvm_cmd(s.sl, table / 'build' / 'scalac' / 'libs', ['src/sc_a/Lib.scala'])
    cli = s.scala_cli('run', table / 'build' / 'ws', ['src/sc_a/Main.scala'], ['--main-class', 'drv.Driver'])
    bad = []
    if jvm[jvm.index('-cp') + 1] != os.pathsep.join(SCALAC) or 'dotty.tools.dotc.Main' not in jvm or \
            jvm[jvm.index('-d') + 1] != 'build/scalac/libs':
        bad.append('scalac: %s' % jvm)
    if jvm[1:1 + len(common.JVM_FLAGS)] != list(common.JVM_FLAGS):
        bad.append('scalac\'s JVM without the three JVM options first: %s' % jvm)
    if [cli[i + 1] for i, x in enumerate(cli) if x == '--java-opt'] != list(common.SCALA_CLI_JVM_FLAGS):
        bad.append('scala-cli\'s run without the JVM options its program takes: %s' % cli)
    for w in ('--js', '--js-version', '1.22.0', '--offline', '--server=false', '-S', '3.8.4', '--jvm', 'system'):
        if w not in cli:
            bad.append('scala-cli lacks %s' % w)
    if cli[cli.index('--workspace') + 1] != 'build/ws':
        bad.append('scala-cli workspace %s' % cli)
    if bad:
        wrong.append(('commands', bad))
    return 1


def self_test():
    wrong = []
    with tempfile.TemporaryDirectory(prefix='inline-bindings-scalac.') as tmp:
        n = conversion_cases(pathlib.Path(tmp), wrong) + split_cases(wrong) + shape_cases(pathlib.Path(tmp), wrong)
    return n, wrong


def main():
    args = sys.argv[1:]
    usage = __doc__.split('\n\n')[0]

    def wrong_command(why):
        print('scalac.py: %s\n%s' % (why, usage), file=sys.stderr)
        sys.exit(2)
    if args == ['--self-test']:
        n, wrong = self_test()
        print('scalac self-test: %d cases, %d as expected' % (n, n - len(wrong)))
        for name, bad in wrong:
            print('  SELF-TEST WRONG: %s: %s' % (name, '; '.join(bad)))
        sys.exit(2 if wrong else 0)
    verbs = ('--from-records', '--lib-jars', '--regenerate')
    opts, rest, verb = {}, [], None
    while args:
        a = args.pop(0)
        if a in verbs:
            if verb:
                wrong_command('one of %s' % ', '.join(verbs))
            verb = a
        elif a in ('--out', '--scala-library', '--jobs') and args:
            opts[a] = args.pop(0)
        elif a.startswith('-'):
            wrong_command('no option %s' % a)
        else:
            rest.append(a)
    if verb == '--from-records':
        if len(rest) != 2:
            wrong_command('--from-records <records/scalac> <table>')
        table = pathlib.Path(rest[1])
        if not (table / 'manifest.json').is_file():
            wrong_command('no manifest in %s' % table)
        name = json.loads((table / 'manifest.json').read_text()).get('table', table.name)
        sys.exit(from_records(pathlib.Path(rest[0]), table, opts.get('--out', HERE / 'oracle' / (name + '.tsv'))))
    if verb in ('--lib-jars', '--regenerate'):
        if len(rest) != 1 or not (pathlib.Path(rest[0]) / 'manifest.json').is_file():
            wrong_command('%s <table>' % verb)
        s = Scalac(rest[0], opts.get('--scala-library', SL), int(opts.get('--jobs', '4')))
        if verb == '--lib-jars':
            sys.exit(s.only_lib_jars())
        sys.exit(s.regenerate(opts.get('--out', HERE / 'oracle' / (s.manifest.get('table', 'table') + '.tsv'))))
    wrong_command('a verb')


if __name__ == '__main__':
    main()
