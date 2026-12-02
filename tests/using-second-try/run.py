#!/usr/bin/env python3
"""tests/using-second-try/run.py <teq> <scala-library jar> <out dir> [--only <prefix>]... [--update|--add]: the legs of
every cell of tests/using-second-try/gen.py against scalac 3.8.4's lines (expected.tsv, captured by capture.py), each
bounded (a teq build or check 120 s, a run 60 s):
  check    `teq compiler check`: accepted where scalac runs, or refused with scalac's first error;
  js, interp, jvm   built and run (node; teq's interpreter; java over scala-library): scalac's line.
A refusal is judged by the tree's judge of a diagnostic (tests/board/dotty.py `comparable`: its line, column and
message). A leg is `<cell>.<leg>` in tests/pending/using-second-try.txt (tests/support/pending.py): the run fails where a
leg that is not scalac's is unlisted, or a listed one now is. The compiler's own timeout, crash or signal on a cell is
that leg's result, judged and listed like a wrong value.
The run FAILS CLOSED on its own records: a malformed captured line, a cell captured twice, a captured cell gen.py does
not make, a scalac record that is no run and no refusal (the oracle's own timeout or crash: no expectation), a cell
gen.py makes that has no captured line, and a leg without a result each fail it. So does a record that is not bound
to its cell's sources as they are (inputs.tsv, tests/support/inputs.py): a source changed with its record kept
fails the run before a leg is judged. The judge's self-test of planted results and records, and the binding's,
run first. Writes under <out dir> alone; the last line gives the counts."""
import concurrent.futures, hashlib, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'tests', 'right-assoc'))
import lines  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'tests', 'board'))
import dotty  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'tests', 'support'))
import inputs  # noqa: E402
import jvm  # noqa: E402
sys.path.insert(0, HERE)
from capture import ORACLE  # noqa: E402

LEGS = ('check', 'js', 'interp', 'jvm')
PLACE = re.compile(r'^(\d+):(\d+): (.*)$')
# teq's refusal: exit 1 and a diagnostic line, never the text alone (a panic's or a crash's message).
DIAG = re.compile(r'^\S*?:\d+:\d+: error: ', re.M)
PENDING = os.path.join(REPO, 'tests', 'pending', 'using-second-try.txt')
INPUTS = os.path.join(HERE, 'inputs.tsv')


def bounded(cmd, cwd, timeout, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 'timeout', '', ''


def refusal(detail):
    """A refusal's first line (`L:C: message`, or a message without a place) as the tree's judge compares it."""
    m = PLACE.match(detail)
    c = dotty.comparable('error', 'Test.scala', int(m.group(1)), int(m.group(2)), [m.group(3)]) if m else dotty.comparable('error', None, 0, 0, [detail])
    return c and c[0]


def judged(expected, got):
    """Whether teq's line `got` is scalac's `expected`: a run by its lines, a refusal by the tree's judge."""
    e, g = expected.split('\t'), got.split('\t')
    if len(e) < 3 or e[1] not in ('run', 'refused') or len(g) < 3 or g[0] != e[0]:
        return False
    if e[1] == 'refused':
        return g[1] == 'refused' and refusal(g[2]) is not None and refusal(g[2]) == refusal(e[2])
    return got == expected


def result_line(cell, code, out, err):
    if code == 'timeout':
        return f'{cell}\ttimeout\t'
    if code == 0:
        return lines.run_line(cell, out)
    if code == 1 and DIAG.search(err + out):
        return lines.refused_line(cell, err + out)
    first = (err.strip().splitlines() or [''])[0].replace(REPO + os.sep, '')
    return f'{cell}\tcrash {code}\t' + first[:160]


def legs_of(teq, sl, cell, src, work):
    os.makedirs(work, exist_ok=True)
    shutil.copy(os.path.join(src, 'Test.scala'), os.path.join(work, 'Test.scala'))
    res = {}
    c, o, e = bounded([teq, 'compiler', 'check', 'Test.scala'], work, 120)
    res['check'] = f'{cell}\trun\t' if c == 0 else result_line(cell, c, o, e)
    c, o, e = bounded([teq, 'compiler', 'build', 'Test.scala', '-o', 'a.js'], work, 120)
    if c == 0:
        c, o, e = bounded(['node', 'a.js'], work, 60)
    res['js'] = result_line(cell, c, o, e)
    c, o, e = bounded([teq, 'interp', 'Test.scala'], work, 120)
    res['interp'] = result_line(cell, c, o, e)
    c, o, e = bounded([teq, 'compiler', 'build', 'Test.scala', '--target', 'jvm', '--classpath', sl, '-o', 'jv'], work, 120)
    if c == 0:
        c, o, e = bounded(jvm.java() + ['-cp', os.path.join(work, 'jv') + ':' + sl, 'TeqMain'], work, 60)
    res['jvm'] = result_line(cell, c, o, e)
    return res


def digest(exp):
    """The scalac record a listed leg was listed against: the first 8 hex digits of its expected.tsv line's sha1."""
    return hashlib.sha1(exp.encode()).hexdigest()[:8]


def leg_results(cell, exp, res):
    out = []
    kind = exp.split('\t')[1]
    for leg in LEGS:
        got = res[leg]
        if leg == 'check' and kind == 'run':
            ok = got == f'{cell}\trun\t'
        else:
            ok = judged(exp, got)
        out.append(f'pass {cell}.{leg}' if ok else f'fail {cell}.{leg}\t[scalac {digest(exp)}] ' + got.split('\t', 1)[1][:200])
    return out


def harness_faults(expected_text, cells, results):
    """What leaves the run's own records unusable, a line each; any of them fails the run."""
    faults = []
    known = set(cells)
    seen = set()
    for n, l in enumerate(expected_text.splitlines(), 1):
        if not l or l.startswith('#'):
            continue
        f = l.split('\t')
        if len(f) < 3:
            faults.append(f'expected.tsv:{n}: a malformed line')
            continue
        if f[0] in seen:
            faults.append(f'expected.tsv:{n}: {f[0]} captured twice')
        seen.add(f[0])
        if f[0] not in known:
            faults.append(f'expected.tsv:{n}: {f[0]} is no cell of gen.py')
        if f[1] not in ('run', 'refused'):
            faults.append(f'expected.tsv:{n}: scalac\'s record of {f[0]} is no run and no refusal ({f[1]}): no expectation')
        elif f[1] == 'refused' and f[2].startswith('?:'):
            faults.append(f'expected.tsv:{n}: scalac\'s refusal of {f[0]} has no diagnostic: no expectation')
    for cell in cells:
        if cell not in seen:
            faults.append(f'{cell}: no captured line (capture.py {cell})')
    for cell, res in results.items():
        if res is None:
            faults.append(f'{cell}: its legs gave no result')
            continue
        for leg in LEGS:
            if leg not in res:
                faults.append(f'{cell}.{leg}: no result')
    return faults


def listed_faults(listed, results, expected):
    """A listed leg's own faults: one that ends abnormally (a crash, a signal, a timeout) where its list names another
    kind, one listed against another scalac record than expected.tsv's now (its note's digest), and one whose verdict
    is not its note's: another kind (a listed refusal that now runs, a listed run now refused) or a refusal at another
    place."""
    faults = []
    for r in results:
        if not r.startswith('fail '):
            continue
        leg, _, line = r[5:].partition('\t')
        if leg not in listed:
            continue
        note, exp = listed[leg], expected.get(leg.rsplit('.', 1)[0])
        m = re.match(r'\[scalac ([0-9a-f]{8})\] (crash -?\d+|\S+)', note)
        if not m or exp is None or m.group(1) != digest(exp):
            faults.append(f'{leg}: listed against another scalac record than expected.tsv\'s (list it again)')
            continue
        kind = re.sub(r'^\[scalac [0-9a-f]{8}\] ', '', line).split('\t')[0]
        if (kind.startswith('crash') or kind == 'timeout') and m.group(2) != kind:
            faults.append(f'{leg}: ends abnormally ({kind}) where its list names {m.group(2)}')
            continue
        got = re.sub(r'^\[scalac [0-9a-f]{8}\] ', '', line).split('\t')
        place = lambda text: re.match(r'\s*(\d+:\d+):', text)
        at, listed_at = place(got[1] if len(got) > 1 else ''), place(note[m.end():])
        if m.group(2) != kind or (kind == 'refused' and (at and at.group(1)) != (listed_at and listed_at.group(1))):
            said = lambda k, a: k + (' at ' + a.group(1) if a else '')
            faults.append(f'{leg}: {said(kind, at)} where its list names {said(m.group(2), listed_at)} (list it again)')
    return faults


def self_test():
    planted = [
        (('c\trun\tb1', 'c\trun\tb1'), True),
        (('c\trun\tb1', 'c\trun\tb2'), False),
        (('c\trefused\t4:19: Not found: l', 'c\trefused\t4:19: Not found: l'), True),
        (('c\trefused\t4:19: Not found: l', 'c\trefused\t4:19: not found: l'), False),
        (('c\trefused\t4:19: Not found: l', 'c\trefused\t4:20: Not found: l'), False),
        (('c\trun\tb1', 'c\tcrash 134\t'), False),
        (('c\trun\tb1', 'c\ttimeout\t'), False),
        (('c\ttimeout\t', 'c\ttimeout\t'), False),
    ]
    for (exp, got), want in planted:
        assert judged(exp, got) == want, (exp, got)
    full = {'c': {leg: 'c\trun\tb1' for leg in LEGS}}
    assert harness_faults('c\trun\tb1\n', ['c'], full) == []
    records = [
        ('c\n', ['c'], full),
        ('c\trun\tb1\nc\trun\tb1\n', ['c'], full),
        ('c\trun\tb1\nd\trun\tb1\n', ['c'], full),
        ('c\ttimeout\t\n', ['c'], full),
        ('c\tcrash 1\tx\n', ['c'], full),
        ('', ['c'], full),
        ('c\trun\tb1\n', ['c'], {'c': {'check': 'c\trun\t'}}),
        ('c\trun\tb1\n', ['c'], {'c': None}),
    ]
    for planted_records in records:
        assert harness_faults(*planted_records), planted_records
    assert harness_faults('c\trefused\t?: Exception in thread main\n', ['c'], full)
    assert result_line('c', 1, '', 'thread main error: crashed') == 'c\tcrash 1\tthread main error: crashed'
    assert result_line('c', 1, '', 'Test.scala:4:19: error: Not found: l').split('\t')[1] == 'refused'
    e = {'c': 'c\trefused\t4:19: Not found: l'}
    d = digest(e['c'])
    listed = {'c.js': f'[scalac {d}] refused 4:19: other', 'c.jvm': f'[scalac {d}] crash 101 x'}
    got = listed_faults(listed, [f'fail c.js\t[scalac {d}] crash 101\tpanicked', f'fail c.jvm\t[scalac {d}] crash 101\tx'], e)
    assert len(got) == 1 and got[0].startswith('c.js: ends abnormally (crash 101)'), got
    assert listed_faults(listed, ['fail c.js\trefused\t4:19: x'], {'c': 'c\trefused\t4:19: PLANTED'})
    assert listed_faults(listed, ['fail c.js\trefused\t4:19: x'], e) == []
    # A listed leg's verdict is its note's: a refusal that now runs, a refusal at another place, a run now refused.
    assert listed_faults(listed, [f'fail c.js\t[scalac {d}] run\tb1'], e)
    assert listed_faults(listed, [f'fail c.js\t[scalac {d}] refused\t4:20: other'], e)
    assert listed_faults({'c.js': f'[scalac {d}] run b1'}, [f'fail c.js\t[scalac {d}] refused\t4:19: x'], e)
    assert listed_faults({'c.js': f'[scalac {d}] run b1'}, [f'fail c.js\t[scalac {d}] run\tb2'], e) == []
    return len(planted) + len(records) + 10


def main():
    a = sys.argv[1:]
    teq, sl, out = os.path.abspath(a[0]), a[1], os.path.abspath(a[2])
    mode = [x for x in a[3:] if x in ('--update', '--add')]
    only = [a[i + 1] for i, x in enumerate(a) if x == '--only']
    # every JVM through tests/support/jvm.py: its planted launches, then this suite's files held to it
    n = self_test() + inputs.self_test() + jvm.suite_self_test(HERE)
    print(f'using-second-try: self-test: {n} of {n} planted results and records judged as planted')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    r = subprocess.run([sys.executable, os.path.join(HERE, 'gen.py'), os.path.join(out, 'table')], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        return 1
    all_cells = [l.split('\t')[0] for l in open(os.path.join(out, 'table', 'cells.tsv')) if l.strip()]
    cells = [c for c in all_cells if any(c.startswith(p) for p in only)] if only else all_cells
    expected_text = open(os.path.join(HERE, 'expected.tsv')).read()
    # Every record is bound to its cell's sources (inputs.tsv): a record captured from other sources fails the run
    # before a leg is judged.
    stale = inputs.faults(open(INPUTS).read() if os.path.exists(INPUTS) else '', expected_text, os.path.join(out, 'table'), ORACLE)
    if stale:
        for f in stale:
            print(f'using-second-try: FAULT {f}')
        print(f'using-second-try: {len(stale)} faults in the records\' binding to their sources and oracle; no leg judged')
        return 1
    expected = {l.split('\t')[0]: l for l in expected_text.splitlines() if l and not l.startswith('#')}
    legs_by_cell = {}
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('JOBS', '8'))) as ex:
        for cell, res in ex.map(lambda c: (c, legs_of(teq, sl, c, os.path.join(out, 'table', 'cells', c), os.path.join(out, 'work', c))), cells):
            legs_by_cell[cell] = res
    faults = harness_faults(expected_text, all_cells, legs_by_cell)
    for f in faults:
        print(f'using-second-try: FAULT {f}')
    results = []
    for cell in cells:
        exp = expected.get(cell)
        if exp is not None and legs_by_cell.get(cell) is not None:
            results.extend(leg_results(cell, exp, legs_by_cell[cell]))
    listed = {}
    for l in (open(PENDING).read().splitlines() if os.path.exists(PENDING) else []):
        if l and not l.startswith('#'):
            name, _, note = l.partition('\t')
            listed[name] = note
    # An abnormal end against its listed kind fails every run; a record changed under a listed leg fails a plain one
    # (a writing run lists it again).
    own = [f for f in listed_faults(listed, results, expected) if not mode or 'abnormally' in f]
    for f in own:
        print(f'using-second-try: FAULT {f}')
    faults += own
    rp = os.path.join(out, 'results.txt')
    open(rp, 'w').write('\n'.join(results) + '\n')
    r = subprocess.run([sys.executable, os.path.join(REPO, 'tests', 'support', 'pending.py'), 'using-second-try', rp] + mode)
    passed = sum(1 for x in results if x.startswith('pass '))
    failed = sum(1 for x in results if x.startswith('fail '))
    print(f'using-second-try: {len(cells)} cells, {passed} legs pass, {failed} fail' + (' as tests/pending/using-second-try.txt lists' if r.returncode == 0 else ', NOT as listed') + (f'; {len(faults)} faults of the records' if faults else ''))
    return 1 if faults else r.returncode


if __name__ == '__main__':
    sys.exit(main())
