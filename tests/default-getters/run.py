#!/usr/bin/env python3
"""tests/default-getters/run.py <teq> <scala-library jar> <out dir> [--only <prefix>]... [--jobs N] [--update|--add]:
the legs of every cell of tests/default-getters/gen.py against scalac 3.8.4's lines (tests/default-getters/expected.tsv,
captured by capture.py), each bounded (a teq build or check 120 s, a run 60 s):
  check    `teq compiler check`: accepted where scalac runs, or refused with scalac's first error (line, column, the
           message's first line);
  js, interp, jvm   built and run (node; teq's interpreter; java over scala-library): scalac's line;
  workers  the JavaScript built at 1, 2 and 8 threads: the three outputs byte-equal (or the three refusals alike);
  split-js, split-interp, split-jvm   a split cell's library built to products (JavaScript and the interpreter's by
           `compiler check --products`, the JVM's by `--target jvm --products`), its client against them, run;
  desc     the two-module witness's library's JVM products: its default getters' descriptors (desc.py), scalac's
           class files' (a local class's getters are named by teq's own design: no such leg).
THE ORACLE of a cell is scalac's line of its program, with ONE exception: a cell of the ENUMERATED lifted-override
family (gen.py's `lifted` mark, by its rule as coded: an A-typed call, A's getter reading the block's val, a winner
that is a class or a trait whose getter reads the var or nothing, which scalac's LambdaLift lifts with another
signature so that the override is lost; and its member form, a local trait's method overridden by an anonymous class) whose program and member twin both run and print
differently is judged by the TWIN's line, a class
of its own ("scalac's lifted getters lose the override: judged by the member twin"), never counted as scalac's; such
a cell holding state the twin moves (gen.py's `moves`: a captured var, a lazy or by-name default, a forward
reference) is not judged at all, named, since neither line is its answer. Nothing else is ever judged by a twin: not a
repeated invocation whose twin prints otherwise, not a local refusal whose twin compiles. A cell whose scalac line is a
crash or a timeout has no expectation: skipped, named; but one ENUMERATED second family, gen.py's `diamond` mark
(diamond.py's structural rule: a class whose chain declares no getter, under two or more local traits declaring a lifted
getter of which neither derives from the other, where scalac's JVM throws IncompatibleClassChangeError), is judged by
its member twin where the twin runs, a class of its own too ("scalac's lifted getters get no forwarder").
A leg is `<cell>.<leg>` in tests/pending/default-getters.txt (tests/support/pending.py): the run fails where a leg that
is not its oracle's is unlisted, or a listed one now is. A record not bound to its cell's sources as they are
(inputs.tsv, tests/support/inputs.py: a source changed with its record kept) fails the run before a leg is judged.
The oracle's, the judge's and the binding's self-tests of planted records run first. Writes under <out dir> alone; the last line gives the counts."""
import concurrent.futures, hashlib, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'tests', 'right-assoc'))
import lines  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'tests', 'support'))
import inputs  # noqa: E402
import jvm  # noqa: E402
sys.path.insert(0, HERE)
from capture import ORACLE  # noqa: E402
INPUTS = os.path.join(HERE, 'inputs.tsv')

TWIN_CLASS = "scalac's lifted getters lose the override: judged by the member twin"
TWIN2_CLASS = "scalac's lifted getters get no forwarder: judged by the member twin"


PENDING = os.path.join(REPO, 'tests', 'pending', 'default-getters.txt')


def bounded(cmd, cwd, timeout, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 'timeout', '', ''


def body(line):
    """A line's kind and text, its cell's name dropped."""
    return line.split('\t', 1)[1] if '\t' in line else line


def oracle(marks, local, twin):
    """(expected kind-and-text, class) of a cell: class 'scalac', 'twin', or 'unjudged: <why>'."""
    if local is None:
        return None, 'unjudged: no captured line'
    lk = local.split('\t')[0]
    # The second family (diamond.py's rule, gen.py's `diamond` mark): scalac's own run throws where the twin runs.
    if 'diamond' in marks and lk.startswith('crash') and twin is not None and twin.split('\t')[0] == 'run':
        if 'moves' in marks:
            return None, 'unjudged: an unforwarded-diamond cell whose twin moves state'
        return twin, 'twin2'
    if lk not in ('run', 'refused'):
        return None, f'unjudged: scalac\'s own run is `{lk}`'
    if 'lifted' in marks and twin is not None and lk == 'run' and twin.split('\t')[0] == 'run' and local != twin:
        if 'moves' in marks:
            return None, 'unjudged: a lifted-override cell whose twin moves state'
        return twin, 'twin'
    return local, 'scalac'


def judge_leg(leg, exp, got):
    """Whether teq's line `got` is the expectation `exp` (both kind-and-text)."""
    if leg == 'check':
        return got.split('\t')[0] == 'run' if exp.split('\t')[0] == 'run' else got == exp
    return got == exp


def digest(exp):
    """The scalac record a listed leg was listed against: the first 8 hex digits of its expected record's sha1, as
    tests/using-second-try's lists carry it."""
    return hashlib.sha1(exp.encode()).hexdigest()[:8]


def stale_listed(listed, failing, digests):
    """The listed legs whose note names another scalac record than expected.tsv's now: a record changed under a
    listed leg (a writing run lists it again)."""
    out = []
    for leg in sorted(set(listed) & set(failing)):
        m = re.match(r'\[scalac ([0-9a-f]{8})\]', listed[leg])
        if digests.get(leg) and (not m or m.group(1) != digests[leg]):
            out.append(f'{leg}: listed against another scalac record than expected.tsv\'s (list it again)')
    return out


def normalize(text):
    """A run's text as a list holds it: temporary paths and the hashed suffix of a local class's name
    (`$1<hash>_<n>`, which moves with the work directory) taken out, whitespace runs made one space."""
    t = re.sub(r'/tmp/[^\s:)\'"]+', '@TMP', text)
    t = re.sub(r'1[a-z0-9]{6}_[0-9]+', '1#', t)
    return ' '.join(t.split())


def observation(judged, c, o, e):
    """What a failing leg is listed with, after the oracle's digest: its judged line (`run` and the output, `refused`
    and the first error, `crash <exit>`, `timeout`) and, for a crash or a timeout, the output's lines and the first
    diagnostic (the first line naming an Error or Exception, else the error stream's first line), normalised,
    bounded at 300 characters."""
    obs = judged.replace('\t', ' ').replace('\n', ' ').strip()
    if obs.startswith(('crash', 'timeout')):
        out = ' | '.join(l.strip() for l in (o or '').splitlines() if l.strip())
        both = ((e or '') + '\n' + (o or '')).splitlines()
        diag = next((l for l in both if re.search(r'\w*(Error|Exception)\b', l)), None)
        if diag is None:
            diag = next((l for l in (e or '').splitlines() if l.strip()), '')
        obs += ' :: out: ' + out + ' :: diag: ' + diag.strip()
    return normalize(obs)[:300]


class Line(str):
    """A leg's judged line, carrying the observation a listed failure binds (`obs`)."""
    def __new__(cls, text, obs):
        s = super().__new__(cls, text)
        s.obs = obs
        return s


def observation_faults(listed, failing, observations):
    """The listed legs whose note holds another observation than this run's: a listed failure binds this compiler's
    whole observation beside the oracle's digest, so another wrong answer, exit or diagnostic is red. A stated reason may
    follow the observation after `; `."""
    out = []
    for leg in sorted(set(listed) & set(failing)):
        seen = observations.get(leg)
        if seen is None:
            continue
        m = re.match(r'\[scalac [0-9a-f]{8}\] ?(.*)$', listed[leg])
        note = m.group(1) if m else listed[leg]
        if note != seen and not note.startswith(seen + '; '):
            out.append(f'{leg}: listed for another observation than this run\'s (list it again): listed `{note[:120]}`, now `{seen[:120]}`')
    return out


def self_test():
    bad = []
    d = digest('refused\t5:48: m')
    if stale_listed({'c.js': f'[scalac {d}] refused 5:48'}, {'c.js'}, {'c.js': d}) != []:
        bad.append('a listed leg bound to its record faulted')
    if not stale_listed({'c.js': f'[scalac {d}] refused 5:48'}, {'c.js'}, {'c.js': digest('refused\t5:51: m')}):
        bad.append("a record moved under a listed leg (the review's 5:48 to 5:51) passed")
    # A listed failure binds the whole observation (the outside pass's FIX 1 on the neighbours): its own passes, a stated
    # reason after it passes, and another value, another exit or another diagnostic at the same exit is red.
    own = observation('crash 3\t', 3, '', 'the local a is not in scope\n')
    lst = {'c.interp': f'[scalac {d}] {own}'}
    if observation_faults(lst, {'c.interp'}, {'c.interp': own}) != []:
        bad.append('a listed leg with its own observation faulted')
    if observation_faults({'c.interp': f'[scalac {d}] {own}; a stated reason'}, {'c.interp'}, {'c.interp': own}) != []:
        bad.append("a listed leg's stated reason after its observation faulted")
    for what, now in (("another value at exit 0 (the review's `run 999999`)", observation('run\t999999', 0, '999999\n', '')),
                      ('another exit', observation('crash 42\t', 42, '', 'the local a is not in scope\n')),
                      ('another diagnostic at the same exit', observation('crash 3\t', 3, '', 'T.f has no default for its parameter 2\n'))):
        if not observation_faults(lst, {'c.interp'}, {'c.interp': now}):
            bad.append(f'a listed leg given {what} passed')
    if observation('crash 1\t', 1, '', 'at /tmp/tmp.AB12/a.js:3\nTypeError: c.m$p1 is not a function in C$1h0pdax_93\n') != \
            observation('crash 1\t', 1, '', 'at /tmp/tmp.ZZ99/a.js:3\nTypeError: c.m$p1 is not a function in C$1lybs1g_93\n'):
        bad.append("two runs differing only in a temporary path and a local class's hash observed apart")
    run12, run11 = 'run\t1 | 2', 'run\t1 | 1'
    planted = [
        ('lifted, twin differs', ('twin,lifted', 'run\t1103', 'run\t3103'), ('run\t3103', 'twin')),
        ('lifted and moving state', ('twin,lifted,moves', 'run\t1102', 'run\t2152'), (None, 'unjudged: a lifted-override cell whose twin moves state')),
        ('a repeated invocation\'s invented exception', ('twin,moves', run11, run12), (run11, 'scalac')),
        ('a local refusal beside a compiling twin', ('twin,moves', 'refused\t9:7: forward reference', 'run\t0'), ('refused\t9:7: forward reference', 'scalac')),
        ('a lifted cell refused locally', ('twin,lifted', 'refused\t3:1: x', 'run\t1'), ('refused\t3:1: x', 'scalac')),
        ('lifted, twin agrees', ('twin,lifted', 'run\t7', 'run\t7'), ('run\t7', 'scalac')),
        ('scalac crashed', ('-', 'crash 1\t', None), (None, "unjudged: scalac's own run is `crash 1`")),
        ('the second family, scalac throwing', ('twin,diamond', 'crash 1\t', 'run\t212'), ('run\t212', 'twin2')),
        ('the second family moving state', ('twin,diamond,moves', 'crash 1\t', 'run\t212'), (None, 'unjudged: an unforwarded-diamond cell whose twin moves state')),
        ('a crash of another cause beside a running twin', ('twin', 'crash 1\t', 'run\t30'), (None, "unjudged: scalac's own run is `crash 1`")),
        ('no captured line', ('-', None, None), (None, 'unjudged: no captured line')),
    ]
    for name, args, want in planted:
        if oracle(*args) != want:
            bad.append(f'oracle: {name}: {oracle(*args)} for {want}')
    legs = [
        (('check', 'run\t5', 'run\t'), True), (('check', 'run\t5', 'refused\t1:1: x'), False),
        (('check', 'refused\t2:3: m', 'refused\t2:3: m'), True), (('check', 'refused\t2:3: m', 'refused\t2:4: m'), False),
        (('js', 'run\t5', 'run\t5'), True), (('js', 'run\t5', 'run\t6'), False), (('jvm', 'run\t5', 'crash 1\t'), False),
    ]
    for (leg, e, g), want in legs:
        if judge_leg(leg, e, g) != want:
            bad.append(f'judge: {leg} {e!r} {g!r}')
    if bad:
        sys.exit('default-getters: SELF-TEST FAILED: ' + '; '.join(bad))
    return len(planted) + len(legs) + 2 + 6


def legs_of(teq, sl, cell, src, work, split):
    os.makedirs(work, exist_ok=True)
    names = sorted(f for f in os.listdir(src) if f.endswith('.scala') and f != 'Twin.scala')
    for f in names:
        shutil.copy(os.path.join(src, f), os.path.join(work, f))
    res = {}

    def line(c, o, e):
        """teq's result as a line: a run's output (exit 0), a refusal's first error, or a crash or a timeout; with the
        observation a listed failure binds (`Line.obs`)."""
        if c == 0 or c == 'timeout':
            judged = body(lines.run_line(cell, o, c))
        elif ': error: ' in o + e:
            judged = body(lines.refused_line(cell, o + e))
        else:
            judged = body(lines.run_line(cell, o, c))
        return Line(judged, observation(judged, c, o, e))
    c, o, e = bounded([teq, 'compiler', 'check'] + names, work, 120)
    res['check'] = 'run\t' if c == 0 else line(c, o, e)
    outs = []
    for th in ('1', '2', '8'):
        c, o, e = bounded([teq, 'compiler', 'build'] + names + ['-o', f'a{th}.js', '--threads', th], work, 120)
        outs.append(('ok', hashlib.sha256(open(os.path.join(work, f'a{th}.js'), 'rb').read()).hexdigest()) if c == 0 else ('refused', line(c, o, e)))
        if th == '1':
            js_built = (c, o, e)
    res['workers'] = 'workers\tequal' if len(set(outs)) == 1 else 'workers\tapart: ' + ' / '.join(x[1][:16] for x in outs)
    c, o, e = js_built
    if c == 0:
        c, o, e = bounded(['node', 'a1.js'], work, 60)
    res['js'] = line(c, o, e)
    c, o, e = bounded([teq, 'interp'] + names, work, 120)
    res['interp'] = line(c, o, e)
    c, o, e = bounded([teq, 'compiler', 'build'] + names + ['--target', 'jvm', '--classpath', sl, '-o', 'jv'], work, 120)
    if c == 0:
        c, o, e = bounded(jvm.java() + ['-Xss512m', '-cp', os.path.join(work, 'jv') + ':' + sl, 'TeqMain'], work, 60)
    res['jvm'] = line(c, o, e)
    if split:
        lib = [f for f in names if f == 'Lib.scala']
        client = [f for f in names if f != 'Lib.scala']
        c, o, e = bounded([teq, 'compiler', 'check', '--products', 'ap', '--sourceroot', work] + lib, work, 120)
        if c != 0:
            res['split-js'] = res['split-interp'] = 'library\t' + line(c, o, e)
        else:
            c2, o2, e2 = bounded([teq, 'compiler', 'build'] + client + ['--sourceroot', work, '--classpath', 'ap', '-o', 'b.js'], work, 120)
            if c2 == 0:
                c2, o2, e2 = bounded(['node', 'b.js'], work, 60)
            res['split-js'] = line(c2, o2, e2)
            c2, o2, e2 = bounded([teq, 'interp'] + client + ['--sourceroot', work, '--classpath', 'ap'], work, 120)
            res['split-interp'] = line(c2, o2, e2)
        c, o, e = bounded([teq, 'compiler', 'build', '--target', 'jvm', '--products', 'jp', '--sourceroot', work, '--classpath', sl] + lib, work, 120)
        if c != 0:
            res['split-jvm'] = 'library\t' + line(c, o, e)
        else:
            c, o, e = bounded([teq, 'compiler', 'build'] + client + ['--target', 'jvm', '--sourceroot', work, '--classpath', 'jp:' + sl, '-o', 'cl'], work, 120)
            if c == 0:
                c, o, e = bounded(jvm.java() + ['-Xss512m', '-cp', ':'.join([os.path.join(work, 'cl'), os.path.join(work, 'jp'), sl]), 'TeqMain'], work, 60)
            res['split-jvm'] = line(c, o, e)
        # The default getters' descriptors of the library's JVM products, scalac's (desc.py).
        jp = os.path.join(work, 'jp')
        if not cell.startswith('SPLIT-witness-'):
            return res  # a local class's names are teq's own design: no descriptor leg
        classes = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(jp) for f in fs
                         if f.endswith('.class') and os.sep + 'scala' + os.sep not in dp + os.sep) if os.path.isdir(jp) else []
        if classes:
            _, jout, _ = bounded(jvm.javap('-s', '-p') + classes, work, 120)
            r = subprocess.run([sys.executable, os.path.join(HERE, 'desc.py')], input=jout, capture_output=True, text=True)
            res['desc'] = 'desc\t' + r.stdout.strip()
        else:
            res['desc'] = 'desc\tno library products'
    return res


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    teq, sl, out = os.path.abspath(a[0]), a[1], os.path.abspath(a[2])
    only = [a[i + 1] for i, x in enumerate(a) if x == '--only']
    jobs = int(a[a.index('--jobs') + 1]) if '--jobs' in a else 8
    mode = [x for x in a[3:] if x in ('--update', '--add')]
    # every JVM through tests/support/jvm.py: its planted launches, then this suite's files held to it
    n = self_test() + inputs.self_test() + jvm.suite_self_test(HERE)
    print(f'default-getters: self-test: {n} of {n} planted records judged as planted')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    table = os.path.join(out, 'table')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'gen.py'), table], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout + r.stderr)
        sys.exit(1)
    print('default-getters: ' + r.stdout.strip())
    # Every record is bound to its cell's sources (inputs.tsv): a record captured from other sources fails the run
    # before a leg is judged.
    stale = inputs.faults(open(INPUTS).read() if os.path.exists(INPUTS) else '', open(os.path.join(HERE, 'expected.tsv')).read(), table, ORACLE)
    if stale:
        for f in stale:
            print(f'default-getters: FAULT {f}')
        print(f'default-getters: {len(stale)} faults in the records\' binding to their sources and oracle; no leg judged')
        sys.exit(1)
    exp = {}
    for l in open(os.path.join(HERE, 'expected.tsv')):
        if l.startswith('#') or not l.strip():
            continue
        k, rest = l.rstrip('\n').split('\t', 1)
        exp[k] = rest
    cells = []
    for l in open(os.path.join(table, 'cells.tsv')):
        c, fam, marks = l.rstrip('\n').split('\t')
        if only and not any(c.startswith(p) for p in only):
            continue
        cells.append((c, fam, marks))
    plan = {c: oracle(marks, exp.get(c), exp.get(c + '~twin')) for c, _, marks in cells}
    twin_judged = sorted(c for c, (_, k) in plan.items() if k == 'twin')
    twin2_judged = sorted(c for c, (_, k) in plan.items() if k == 'twin2')
    unjudged = sorted((c, k) for c, (_, k) in plan.items() if k.startswith('unjudged'))
    print(f'default-getters: {len(twin_judged)} cells judged by their member twin ({TWIN_CLASS}): ' + ' '.join(twin_judged))
    print(f'default-getters: {len(twin2_judged)} cells judged by their member twin ({TWIN2_CLASS}): ' + ' '.join(twin2_judged))
    print(f'default-getters: {len(unjudged)} cells not judged: ' + '; '.join(f'{c} ({k[10:]})' for c, k in unjudged))

    def one(cell):
        c, fam, marks = cell
        e, k = plan[c]
        if e is None:
            return c, None, k
        return c, legs_of(teq, sl, c, os.path.join(table, 'cells', c), os.path.join(out, 'work', c), 'split' in marks), k
    with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(one, cells))
    lines_out, passed, failed, by_class, digests, observations = [], 0, 0, {}, {}, {}
    for c, res, k in results:
        if res is None:
            lines_out.append(f'skip {c}\t{k}')
            continue
        e = plan[c][0]
        for leg, got in sorted(res.items()):
            if leg == 'desc':
                want = exp.get(c + '~desc')
                if want is None:
                    lines_out.append(f'skip {c}.desc\tno captured descriptors')
                    continue
                ok = got == want
            else:
                ok = got == 'workers\tequal' if leg == 'workers' else judge_leg(leg, e, got)
            if ok:
                lines_out.append(f'pass {c}.{leg}')
                passed += 1
                by_class[k] = by_class.get(k, 0) + 1
            else:
                want_rec = exp.get(c + '~desc') if leg == 'desc' else e
                digests[f'{c}.{leg}'] = digest(want_rec)
                # A leg whose line was made of a run carries its observation; another (workers, desc, a library's
                # refusal) is its own line, normalised.
                observations[f'{c}.{leg}'] = getattr(got, 'obs', None) or normalize(got.replace('\t', ' ').replace('\n', ' '))[:300]
                lines_out.append(f'fail {c}.{leg}\t[scalac {digests[f"{c}.{leg}"]}] ' + observations[f'{c}.{leg}'])
                failed += 1
    rp = os.path.join(out, 'results.txt')
    open(rp, 'w').write(''.join(l + '\n' for l in lines_out))
    listed = dict(l.rstrip('\n').split('\t', 1) for l in open(PENDING) if '\t' in l and not l.startswith('#')) if os.path.exists(PENDING) else {}
    failing = {l.split('\t')[0][5:] for l in lines_out if l.startswith('fail ')}
    stale = [] if mode else stale_listed(listed, failing, digests) + observation_faults(listed, failing, observations)
    for f in stale:
        print(f'default-getters: FAULT {f}')
    r = subprocess.run([sys.executable, os.path.join(REPO, 'tests', 'support', 'pending.py'), 'default-getters', rp] + mode + (['--partial'] if only else []))
    twins, twins2 = by_class.get('twin', 0), by_class.get('twin2', 0)
    print(f'default-getters: {len(cells)} cells, {passed} legs pass ({twins} of them {TWIN_CLASS}; {twins2} {TWIN2_CLASS}), {failed} fail'
          + (' as tests/pending/default-getters.txt lists' if r.returncode == 0 else ', NOT as listed'))
    sys.exit(1 if stale else r.returncode)


if __name__ == '__main__':
    main()
