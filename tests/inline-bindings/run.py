#!/usr/bin/env python3
"""tests/inline-bindings/run.py --self-test
   tests/inline-bindings/run.py <table> --teq <binary> --scala-library <jar> [--who <name>] [--scalac-jars <dir>]
                                [--cells <a,b>] [--jobs <n>] [--olib | --commands]
runs teq's legs of each cell of a table gen.py wrote (<table>, e.g. out/inline-bindings/where) into
<table>/records/<who>/<cell>.json, the records judge.py reads (who: teq unless named).

A cell's legs are the manifest's builds on its targets. whole: Lib.scala and Main.scala built together; products:
the library built first (`--products`: the JVM's for jvm, `compiler check`'s for js and interp) and Main.scala
against them; teqjar: against those products zipped into a jar; scalacjar: against scalac's library jar
<scalac-jars>/<cell>.jar (default <table>/scalac-jars, scalac.py --lib-jars; a jar missing is the leg's step
`scalac-jar` failed). jvm: `teq compiler build --target jvm -o`, then `java TeqMain`; js: `-o <x>.js`, then node;
interp: `teq interp`. scala-library's jar is on every classpath.

Each cell alone: its own build directory under <table>/build/<who>/, removed after; a cell that fails in any way,
the runner's own error included, has its record, and no cell stops another. Every command runs from <table>, the
paths it is given relative to it, under its bound (BOUNDS, seconds), its process group killed at the bound: the
step records `timeout`, and the judge does not judge its leg. What a step captured is kept to CAP characters a
stream (more is flagged) and written placeless (common.py: <out>, <repo>, <home>, <tmp>); a step's command names
the binary <teq>, scala-library's jar <scala-library> and the jars' directory <scalac-jars>. A record that still
holds a machine's path is an error of the run (and the judge does not judge it). The binary is named in
<table>/records/binary-<who>.json by its sha256 and size, at the start and again at the end, never by its path; each
record carries that digest and the digest of its cell's sources (judge.sources_digest of src/<cell>/), which the
judge holds it to.

--olib: instead, the library built with `-o lib.jar` (`--target jvm`, and again with `--all-mains`) and a client
built and run against that jar: <table>/records/olib-<who>/<cell>.json, which the judge does not read.

--commands: the legs' commands of the cells (--cells, else all), a line each after a line naming the leg, as a
record would show them; nothing is run.

--self-test: a table of planted cells run by stand-ins of teq, java and node (cells that pass, refuse, run past
the bound with a child holding the output, raise in the runner, print the machine's paths, print another login's
home, throw a NullPointerException, lack scalac's jar), its records judged by judge.py's functions.

Exit status: 0 when every cell's record is whole and placeless, 1 when not, 2 for a wrong command or a failed
self-test.
"""
import concurrent.futures
import json
import os
import pathlib
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import common  # noqa: E402
import judge  # noqa: E402

BOUNDS = {'teq': 60, 'java': 30, 'node': 30, 'interp': 60, 'version': 30}


class Run:
    def __init__(self, table, teq, sl, who='teq', scalac_jars=None, bounds=None, java='java', node='node', dry=False):
        self.table = pathlib.Path(table).resolve()
        self.manifest = json.loads((self.table / 'manifest.json').read_text(encoding='utf-8'))
        self.dry = dry
        self.teq, self.sl, self.who = os.path.abspath(teq), os.path.abspath(sl), who
        self.jars = pathlib.Path(scalac_jars).resolve() if scalac_jars else self.table / 'scalac-jars'
        self.bounds = dict(bounds or BOUNDS)
        self.java, self.node = java, node
        self.quiet = False
        self.places = common.Places(self.table)
        self.build = self.table / 'build' / who
        self.tmp = self.build / 'temp'
        self.env = dict(os.environ)
        self.env.update(TEQ_NO_CACHE='1', TMPDIR=str(self.tmp))
        self.env.pop('RUST_BACKTRACE', None)

    def rel(self, p):
        """A path under the table relative to it; one outside it (scalac's jars read where they are) as it is, and
        shown by its placeholder."""
        p = pathlib.Path(p).resolve()
        if str(p).startswith(str(self.table) + os.sep):
            return os.path.relpath(str(p), str(self.table))
        return str(p)

    def shown(self, arg):
        a = str(arg)
        if a == self.teq:
            return '<teq>'
        a = a.replace(self.sl, '<scala-library>').replace(str(self.jars), '<scalac-jars>')
        return self.places.text(a)

    def step(self, name, cmd, bound):
        """A command run under its bound -> its step."""
        if self.dry:
            return {'name': name, 'cmd': [self.shown(c) for c in cmd], 'rc': 0, 'stdout': '', 'stderr': '',
                    'timeout': False, 'stdout_truncated': False, 'stderr_truncated': False, 'secs': 0}
        rc, out, err, timed, secs = common.bounded(cmd, self.table, self.env, self.bounds[bound])
        out, out_cut = common.cap(self.places.text(out))
        err, err_cut = common.cap(self.places.text(err))
        s = {'name': name, 'cmd': [self.shown(c) for c in cmd], 'rc': rc, 'stdout': out, 'stderr': err,
             'timeout': timed, 'stdout_truncated': out_cut, 'stderr_truncated': err_cut, 'secs': secs}
        return s

    def cp(self, *more):
        return os.pathsep.join([self.sl] + [self.rel(m) for m in more])

    def legs(self, c, bdir):
        b = self.teq
        lib, main = self.rel(self.table / 'src' / c / 'Lib.scala'), self.rel(self.table / 'src' / c / 'Main.scala')
        builds, targets = self.manifest['builds'], self.manifest['targets']
        pjvm, pjs = bdir / 'pjvm', bdir / 'pjs'
        lib_jvm = lib_js = None
        if any(x in ('products', 'teqjar') for x in builds):
            lib_jvm = self.step('lib-jvm-products', [b, 'compiler', 'build', lib, '--classpath', self.sl,
                                                     '--target', 'jvm', '--products', self.rel(pjvm)], 'teq')
            lib_js = self.step('lib-check-products', [b, 'compiler', 'check', lib, '--products', self.rel(pjs)], 'teq')
        jar_jvm, jar_js = bdir / 'teq-jvm-lib.jar', bdir / 'teq-js-lib.jar'
        if 'teqjar' in builds:
            if lib_jvm['rc'] == 0:
                common.zip_dir(pjvm, jar_jvm)
            if lib_js['rc'] == 0:
                common.zip_dir(pjs, jar_js)
        scjar = self.jars / (c + '.jar')
        legs = []
        for target in targets:
            for build in builds:
                steps, up, srcs = [], None, [main]
                if build == 'whole':
                    srcs = [lib, main]
                elif build == 'products':
                    up = pjvm if target == 'jvm' else pjs
                    steps.append(lib_jvm if target == 'jvm' else lib_js)
                elif build == 'teqjar':
                    up = jar_jvm if target == 'jvm' else jar_js
                    steps.append(lib_jvm if target == 'jvm' else lib_js)
                else:
                    up = scjar
                    there = scjar.is_file()
                    steps.append({'name': 'scalac-jar', 'cmd': ['<scalac-jars>/%s.jar' % c], 'rc': 0 if there else 1,
                                  'stdout': '', 'stderr': '' if there else 'scalac jar missing', 'timeout': False,
                                  'stdout_truncated': False, 'stderr_truncated': False})
                if steps and steps[-1]['rc'] != 0:
                    legs.append({'build': build, 'target': target, 'steps': steps})
                    continue
                cp = self.cp(*([up] if up else []))
                if target == 'interp':
                    s = self.step('interp', [b, 'interp'] + srcs + ['--classpath', cp], 'interp')
                    s['kind'] = 'interp'
                    steps.append(s)
                else:
                    out = bdir / ('out-%s-%s%s' % (target, build, '.js' if target == 'js' else ''))
                    s = self.step('build', [b, 'compiler', 'build'] + srcs + ['--classpath', cp, '--target', target,
                                                                              '-o', self.rel(out)], 'teq')
                    steps.append(s)
                    if s['rc'] == 0:
                        if target == 'js':
                            r = self.step('run', [self.node, self.rel(out)], 'node')
                            r['kind'] = 'node'
                        else:
                            r = self.step('run', common.java(self.java, '-Djava.io.tmpdir=' + self.rel(self.tmp), '-cp',
                                                  os.pathsep.join([self.rel(out), cp]), 'TeqMain'), 'java')
                            r['kind'] = 'jvm'
                        steps.append(r)
                legs.append({'build': build, 'target': target, 'steps': steps})
        return {'who': self.who, 'cell': c, 'legs': legs}

    def commands(self, cells):
        """The legs' commands of the cells, as their records would show them -> lines; nothing is run."""
        lines = []
        for c in cells:
            bdir = common.fresh(self.build / c, self.build)
            try:
                rec = self.legs(c, bdir)
            finally:
                common.remove_under(bdir, self.build)
            for leg in rec['legs']:
                lines.append('%s %s:%s' % (c, leg['build'], leg['target']))
                lines += ['  %s: %s' % (s['name'], ' '.join(s['cmd'])) for s in leg['steps']]
        return lines

    def olib(self, c, bdir):
        b = self.teq
        lib, main = self.rel(self.table / 'src' / c / 'Lib.scala'), self.rel(self.table / 'src' / c / 'Main.scala')
        jar = bdir / 'lib.jar'
        steps = [self.step('lib-o-jar', [b, 'compiler', 'build', lib, '--classpath', self.sl, '--target', 'jvm', '-o',
                                         self.rel(jar)], 'teq'),
                 self.step('lib-o-jar-all-mains', [b, 'compiler', 'build', lib, '--classpath', self.sl, '--target',
                                                   'jvm', '--all-mains', '-o', self.rel(jar)], 'teq')]
        entries = []
        if jar.is_file():
            with zipfile.ZipFile(jar) as z:
                entries = z.namelist()
            out = bdir / 'out'
            s = self.step('build', [b, 'compiler', 'build', main, '--classpath', self.cp(jar), '--target', 'jvm', '-o',
                                    self.rel(out)], 'teq')
            steps.append(s)
            if s['rc'] == 0:
                r = self.step('run', common.java(self.java, '-Djava.io.tmpdir=' + self.rel(self.tmp), '-cp',
                                      os.pathsep.join([self.rel(out), self.cp(jar)]), 'TeqMain'), 'java')
                r['kind'] = 'jvm'
                steps.append(r)
        return {'who': self.who, 'cell': c, 'jar_entries': entries, 'steps': steps}

    def runner_error(self, c, e):
        why = self.places.text('runner error: %s: %s' % (type(e).__name__, e))
        step = {'name': 'runner', 'cmd': [], 'rc': 1, 'stdout': '', 'stderr': why, 'timeout': False,
                'stdout_truncated': False, 'stderr_truncated': False}
        return {'who': self.who, 'cell': c, 'legs': [{'build': b, 'target': t, 'steps': [dict(step)]}
                                                     for t in self.manifest['targets'] for b in self.manifest['builds']]}

    def cell(self, c, olib=False, make=None):
        """The cell's record, always written -> None, or what made the run's record of it not whole."""
        bdir = self.build / c
        error = None
        # bound to the sources it compiles: the judge holds each record to src/<cell>/ as it is when judged
        sources = judge.sources_digest(self.table / 'src' / c)
        try:
            common.fresh(bdir, self.build)
            rec = (make or (self.olib if olib else self.legs))(c, bdir)
        except Exception as e:      # the runner's own fault: the cell's legs say so, and the run goes on
            rec, error = self.runner_error(c, e), 'runner error'
        try:
            common.remove_under(bdir, self.build)
        except (OSError, SystemExit):
            pass
        left = common.leftover(rec)
        if left:
            error = 'a machine path left in its record (%s)' % left
        # bound to the run's binary: the judge holds each record to its run's header (binary-<who>.json)
        rec['binary'] = getattr(self, 'binary_sha', None)
        rec['sources'] = sources
        common.write_record(self.table / 'records' / (('olib-' if olib else '') + self.who) / (c + '.json'), rec)
        return error

    def binary(self):
        """The binary as the run's header names it: its digest, which binds every record, and its size."""
        return {'sha256': common.sha256(self.teq) if os.path.isfile(self.teq) else None,
                'size': os.path.getsize(self.teq) if os.path.isfile(self.teq) else None}

    def run(self, cells, jobs, olib=False, make=None):
        """-> the cells whose records are not whole and placeless, with why."""
        self.tmp.mkdir(parents=True, exist_ok=True)
        header = self.table / 'records' / ('binary-%s%s.json' % ('olib-' if olib else '', self.who))
        start = self.binary()
        self.binary_sha = start['sha256']
        common.write_record(header, {'who': self.who, 'start': start, 'cells': len(cells), 'jobs': jobs})
        errors = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            for c, err in zip(cells, pool.map(lambda c: self.cell(c, olib, make), cells)):
                if err:
                    errors[c] = err
                    if not self.quiet:
                        print('run.py: %s: %s' % (c, err), flush=True)
        finish = self.binary()
        head = {'who': self.who, 'start': start, 'finish': finish, 'cells': len(cells), 'jobs': jobs,
                'changed': start['sha256'] != finish['sha256'], 'not_whole': sorted(errors)}
        left = common.leftover(head)
        if left:
            errors['binary-' + self.who] = 'a machine path left in the binary record (%s)' % left
        if head['changed']:
            errors['binary-' + self.who] = 'the binary changed during the run'
        common.write_record(header, head)
        return errors


# ---------------------------------------------------------------- self-test

GOOD = 'start\ninit H\ninit O\n42\nend\n'
STAND_TEQ = r'''
import os, sys, time
a = sys.argv[1:]
text = ' '.join(a)
if a == ['--version']:
    print('teq 0.0.0 stand-in'); sys.exit(0)
main = 'Main.scala' in text
if main and 'st_refuse' in text:
    sys.stderr.write('src/st_refuse/Main.scala:3:5: error: value get is not a member of O\n1 error found\n'); sys.exit(1)
if main and 'st_paths' in text:
    sys.stderr.write(os.getcwd() + '/src/st_paths/Main.scala:1:1: error: not found: ' + os.environ['STAND_HOME'] +
                     '/x, ' + '/tm' + 'p/y and ' + os.environ['STAND_REPO'] + '/z\n1 error found\n'); sys.exit(1)
if main and 'st_leftover' in text:
    sys.stderr.write('src/st_leftover/Main.scala:1:1: error: not found: ' + '/ho' + 'me/someone/x\n1 error found\n')
    sys.exit(1)
if '--products' in a:
    d = a[a.index('--products') + 1]; os.makedirs(d, exist_ok=True); open(os.path.join(d, 'x.class'), 'w').write('x')
if '-o' in a:
    open(a[a.index('-o') + 1], 'w').write('out\n')
if a[0] == 'interp':
    if 'st_npe' in text:
        sys.stdout.write('start\ninit H\n')
        sys.stderr.write('Exception in thread "main" java.lang.NullPointerException: Cannot invoke "p.O$.n()"\n')
        sys.exit(1)
    sys.stdout.write(os.environ['STAND_GOOD'])
'''
STAND_NODE = r'''
import os, subprocess, sys, time
f = sys.argv[1]
if 'st_hang' in f:
    subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    time.sleep(60)
if 'st_npe' in f:
    sys.stdout.write('start\ninit H\n')
    sys.stderr.write(os.path.abspath(f) + ":9\n    H$().key.n\n TypeError: Cannot read properties of null (reading 'n')\n")
    sys.exit(1)
sys.stdout.write(os.environ['STAND_GOOD'])
'''
STAND_JAVA = r'''
import os, sys
cp = sys.argv[sys.argv.index('-cp') + 1]
if 'st_npe' in cp:
    sys.stdout.write('start\ninit H\n')
    sys.stderr.write('Exception in thread "main" java.lang.NullPointerException: Cannot invoke "p.O$.n()"\n')
    sys.exit(1)
sys.stdout.write(os.environ['STAND_GOOD'])
'''
# cell -> (the verdict of each leg, or of the legs named), and what the run says of its record
SELF_CELLS = {
    'st_good': ('AS SCALAC', {}, None),
    'st_refuse': ('REFUSED', {}, None),
    'st_hang': ('AS SCALAC', {('whole', 'js'): 'NOT JUDGED', ('products', 'js'): 'NOT JUDGED',
                              ('scalacjar', 'js'): 'NOT JUDGED', ('teqjar', 'js'): 'NOT JUDGED'}, None),
    'st_raise': ('NOT JUDGED', {}, 'runner error'),
    'st_paths': ('REFUSED', {}, None),
    'st_leftover': ('NOT JUDGED', {}, 'a machine path left in its record'),
    'st_npe': ('AS SCALAC', {}, None),
    'st_nojar': ('AS SCALAC', {('scalacjar', t): 'NOT JUDGED' for t in ('jvm', 'js', 'interp')}, None),
}


def self_test():
    """-> (cases, wrong)"""
    with tempfile.TemporaryDirectory(prefix='inline-bindings-run.') as tmp:
        return self_test_in(pathlib.Path(tmp))


def self_test_in(tmp):
    wrong = []
    stand = tmp / 'bin'
    stand.mkdir()
    tools = {}
    for name, body in (('teq', STAND_TEQ), ('node', STAND_NODE), ('java', STAND_JAVA)):
        p = stand / name
        p.write_text('#!%s\n%s' % (sys.executable, body))
        p.chmod(0o755)
        tools[name] = str(p)
    sl = tmp / 'scala-library.jar'
    sl.write_text('jar')
    table = tmp / 'out' / 'table'
    man = {'cells': [{'id': c, 'recv': '-', 'obj': '-', 'body': '-'} for c in SELF_CELLS],
           'builds': ['whole', 'products', 'scalacjar', 'teqjar'], 'targets': ['jvm', 'js', 'interp'],
           'oracles': ['jvm-whole', 'jvm-apart', 'sjs-whole', 'sjs-apart'], 'binaries': ['teq'], 'table': 'selftest'}
    for c in SELF_CELLS:
        (table / 'src' / c).mkdir(parents=True)
        for f in ('Lib.scala', 'Main.scala'):
            (table / 'src' / c / f).write_text('package %s\n' % c)
        if c != 'st_nojar':
            (table / 'scalac-jars').mkdir(exist_ok=True)
            with zipfile.ZipFile(table / 'scalac-jars' / (c + '.jar'), 'w') as z:
                z.writestr('%s/O.class' % c, 'x')
    (table / 'manifest.json').write_text(json.dumps(man))
    os.environ.update(STAND_GOOD=GOOD, STAND_HOME=os.path.expanduser('~'), STAND_REPO=str(common.REPO))
    run = Run(table, tools['teq'], sl, who='teq', bounds=dict(BOUNDS, node=2), java=tools['java'], node=tools['node'])
    run.quiet = True

    def make(c, bdir):
        if c == 'st_raise':
            raise OSError('planted: the runner cannot write ' + str(bdir))
        return run.legs(c, bdir)
    errors = run.run(list(SELF_CELLS), jobs=4, make=make)
    n = 0
    # what the run said of each record
    n += 1
    want = {c: e for c, (_v, _o, e) in SELF_CELLS.items() if e}
    got = {c: e.split(' (')[0] for c, e in errors.items()}
    if got != want:
        wrong.append(('run-errors', ['got %s, want %s' % (got, want)]))
    # every record whole; placeless but the planted leftover; the build directories removed
    n += 1
    bad = []
    for c in SELF_CELLS:
        obj, why = judge.read_json(table / 'records' / 'teq' / (c + '.json'))
        if (obj is None) != (c == 'st_leftover'):
            bad.append('%s: %s' % (c, why))
    left = [p.name for p in (table / 'build' / 'teq').iterdir() if p.name != 'temp']
    if left:
        bad.append('build directories left: %s' % left)
    if bad:
        wrong.append(('records-whole-placeless', bad))
    # the placeholders in the record of the cell that printed the machine's paths
    n += 1
    text = (table / 'records' / 'teq' / 'st_paths.json').read_text()
    want_marks = ['<out>/src/st_paths/Main.scala:1:1: error', '<home>/x', '<tmp>/y', '<repo>/z', '<teq>',
                  '<scala-library>']
    missing = [w for w in want_marks if w not in text]
    good = json.loads((table / 'records' / 'teq' / 'st_good.json').read_text())
    runs = [s['cmd'] for leg in good['legs'] for s in leg['steps'] if s.get('kind') == 'jvm']
    if not runs or any('-Djava.io.tmpdir=build/teq/temp' not in c for c in runs):
        missing.append('the JVM run\'s relative temporary directory as it is: %s' % runs[:1])
    if not runs or any(c[1:1 + len(common.JVM_FLAGS)] != list(common.JVM_FLAGS) for c in runs):
        missing.append('the JVM run without the three JVM options first: %s' % runs[:1])
    home = os.path.expanduser('~')
    said = run.places.text('build/x/tmp/y, ' + '/tm' + 'p/y, a=' + '/tm' + 'p/z, %s/w, %sx/v, %s/u' % (
        home, home, table))
    want = 'build/x/tmp/y, <tmp>/y, a=<tmp>/z, <home>/w, %sx/v, <out>/u' % home
    if said != want:
        missing.append('placeholders put where a path does not begin or end: %r, want %r' % (said, want))
    if missing or common.MACHINE_RE.search(text):
        wrong.append(('placeholders', ['missing %s; a path %s' % (missing, common.MACHINE_RE.search(text))]))
    # the binary's record: its fields alone (the judge's), sha256 and size, start and finish, no path
    n += 1
    head, why = judge.read_json(table / 'records' / 'binary-teq.json')
    if head is None or set(head) != judge.HEADER_KEYS or set(head['start']) != judge.SIDE_KEYS \
            or len(head['finish']['sha256'] or '') != 64 \
            or head['changed'] or tools['teq'] in json.dumps(head) or str(stand) in json.dumps(head):
        wrong.append(('binary-record', [str(why or head)]))
    # the records judged: each cell's legs as planted, the NPE through its placeless node trace too
    n += 1
    lines = ['\t'.join([c, o, 'answer', 'threw NPE' if c == 'st_npe' else 'ok',
                        json.dumps(['start', 'init H'] if c == 'st_npe' else GOOD.splitlines()), '[]'])
             for c in SELF_CELLS for o in man['oracles']]
    (tmp / 'oracle.tsv').write_text('\n'.join([judge.oracle_header(man)] + lines) + '\n')
    rows, problems = judge.judge(table, man, oracle=tmp / 'oracle.tsv')
    bad = []
    for r in rows:
        default, over, _e = SELF_CELLS[r['cell']]
        want = over.get((r['build'], r['target']), default)
        if r['teq_verdict'] != want:
            bad.append('%s %s %s: %s, want %s (%s)' % (r['cell'], r['build'], r['target'], r['teq_verdict'], want,
                                                      r['teq_why'] or r['teq']))
    hang = [r['teq_why'] for r in rows if r['cell'] == 'st_hang' and r['target'] == 'js']
    if not all('past its bound' in h for h in hang):
        bad.append('the hanging run is not named past its bound: %s' % hang)
    hung = json.loads((table / 'records' / 'teq' / 'st_hang.json').read_text())
    secs = [s['secs'] for leg in hung['legs'] for s in leg['steps'] if s.get('timeout')]
    if len(secs) != 4 or max(secs) > run.bounds['node'] + 5:
        bad.append('the hanging runs and their child not stopped at the bound: %s' % secs)
    jar = [r['teq_why'] for r in rows if r['cell'] == 'st_nojar' and r['build'] == 'scalacjar']
    if not all(h == 'scalac jar missing' for h in jar):
        bad.append('the missing jar is not named: %s' % jar)
    if [p for p in problems if 'st_leftover' not in p]:
        bad.append('problems: %s' % problems)
    if bad:
        wrong.append(('verdicts', bad))
    return n, wrong


def main():
    args = sys.argv[1:]
    usage = __doc__.split('\n\n')[0]
    if args == ['--self-test']:
        n, wrong = self_test()
        print('run self-test: %d cases, %d as expected' % (n, n - len(wrong)))
        for name, bad in wrong:
            print('  SELF-TEST WRONG: %s: %s' % (name, '; '.join(bad)))
        sys.exit(2 if wrong else 0)
    opts, rest, flags = {}, [], set()
    values = ('--teq', '--scala-library', '--who', '--scalac-jars', '--cells', '--jobs')
    while args:
        a = args.pop(0)
        if a in values and args:
            opts[a] = args.pop(0)
        elif a in ('--olib', '--commands'):
            flags.add(a)
        elif a.startswith('-'):
            print('run.py: no option %s\n%s' % (a, usage), file=sys.stderr)
            sys.exit(2)
        else:
            rest.append(a)
    if len(rest) != 1 or '--teq' not in opts or '--scala-library' not in opts:
        print('run.py: a table, --teq and --scala-library\n' + usage, file=sys.stderr)
        sys.exit(2)
    table = pathlib.Path(rest[0])
    if not (table / 'manifest.json').is_file() or not os.path.isfile(opts['--teq']):
        print('run.py: no manifest in %s, or no binary %s' % (table, opts['--teq']), file=sys.stderr)
        sys.exit(2)
    who = opts.get('--who', 'teq')
    if not who.replace('-', '').isalnum():
        print('run.py: a who of letters and digits: %r' % who, file=sys.stderr)
        sys.exit(2)
    run = Run(table, opts['--teq'], opts['--scala-library'], who=who, scalac_jars=opts.get('--scalac-jars'),
              dry='--commands' in flags)
    cells = [c['id'] for c in run.manifest['cells']]
    if '--cells' in opts:
        keep = opts['--cells'].split(',')
        unknown = [c for c in keep if c not in cells]
        if unknown:
            print('run.py: cells not in the manifest: %s' % unknown, file=sys.stderr)
            sys.exit(2)
        cells = [c for c in cells if c in keep]
    if '--commands' in flags:
        print('\n'.join(run.commands(cells)))
        return
    jobs = int(opts.get('--jobs', '4'))
    errors = run.run(cells, max(1, jobs), olib='--olib' in flags)
    print('run.py: %s, %d cells by %s: %d records whole and placeless, %d not' % (
        run.manifest.get('table', table.name), len(cells), who, len(cells) - len(errors), len(errors)))
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
