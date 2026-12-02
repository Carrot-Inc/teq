#!/usr/bin/env python3
"""tests/support/inputs.py: a table's records bound to their programs' bytes.

A table that keeps scalac's records in expected.tsv keeps beside it inputs.tsv: a line `<cell>\t<digest>` for every
cell a record names (`<cell>` or `<cell>~<variant>`), the digest the sha1 (16 hex digits) of the files of the cell's
directory in the generated table, each by its name relative to the directory and its bytes. No absolute path is part
of it, so a table generated elsewhere binds the same. A record whose cell's digest is not the bound one was captured
from other sources: the table's run names the cell and fails before it judges a leg.
The ORACLE is an input too: a record is scalac's answer under the capture's compiler, its options and its library.
Each table defines its oracle once, in its capture's own constants, which its capture's command reads (`{"scalac":
<version>, "library": <version>, "options": [...], "main": <class>}`). inputs.tsv's header holds the oracle the
records were captured under, and a run whose table's oracle is another fails before it judges a leg. A capture checks
that the compiler it is given is its oracle's version (`compiler`).
  check <inputs.tsv> <expected.tsv> <table> <oracle json> [<prefix>...]  the faults of the records the prefixes leave
                                     out (a capture's kept records) and of the oracle, exit 1 on any; with no prefix,
                                     of every record
  write <inputs.tsv> <expected.tsv> <table> <oracle json>   binds every record's cell to its digest now, under the
                                     oracle (after a capture, or once for records captured from the sources as they
                                     stand)
  compiler <oracle json> <scalac class path> <scala-library jar>   exit 1 where scalac's `-version` is not the
                                     oracle's or the library's jar is not its version's
  --self-test                        planted tables, judged as planted"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile

HEADER = '# The inputs each record of expected.tsv is bound to: `<cell>\\t<digest>` (tests/support/inputs.py).'
ORACLE = '# oracle: '


def oracle_text(oracle):
    return json.dumps(oracle, sort_keys=True, separators=(',', ':'))


def digest(cell_dir):
    files = []
    for root, _, names in os.walk(cell_dir):
        for n in names:
            p = os.path.join(root, n)
            with open(p, 'rb') as fh:
                files.append([os.path.relpath(p, cell_dir).replace(os.sep, '/'), hashlib.sha1(fh.read()).hexdigest()])
    form = json.dumps(sorted(files), separators=(',', ':'))
    return hashlib.sha1(form.encode()).hexdigest()[:16]


def cell_of(key):
    return key.split('~')[0]


def recorded(expected_text):
    """The cells expected.tsv's records name."""
    return sorted({cell_of(l.split('\t')[0]) for l in expected_text.splitlines() if l and not l.startswith('#')})


def read(text):
    """({cell: digest}, faults) of an inputs.tsv."""
    bound, faults = {}, []
    for n, l in enumerate(text.splitlines(), 1):
        if not l or l.startswith('#'):
            continue
        f = l.split('\t')
        if len(f) != 2 or len(f[1]) != 16 or any(ch not in '0123456789abcdef' for ch in f[1]):
            faults.append(f'inputs.tsv:{n}: a malformed line')
        elif f[0] in bound:
            faults.append(f'inputs.tsv:{n}: {f[0]} bound twice')
        else:
            bound[f[0]] = f[1]
    return bound, faults


def bound_oracle(text):
    """The oracle inputs.tsv's header names, its text as written, or None."""
    for l in text.splitlines():
        if l.startswith(ORACLE):
            return l[len(ORACLE):]
    return None


def faults(inputs_text, expected_text, table, oracle, skip=()):
    """The faults of the records' binding: an oracle other than the table's (`oracle`, its capture's) or none; a cell
    a record names that has no generated directory, no bound digest, or another digest than its directory's; a bound
    cell no record names. Cells starting with a prefix of `skip` are left out (a capture recaptures them)."""
    bound, out = read(inputs_text)
    was = bound_oracle(inputs_text)
    if was is None:
        out.append('inputs.tsv names no oracle: the records were captured under none it records (capture the table again)')
    elif was != oracle_text(oracle):
        out.append(f'the records were captured under another oracle than the capture\'s now: {was} against {oracle_text(oracle)} (capture the table again)')
    cells = recorded(expected_text)
    for cell in cells:
        if any(cell.startswith(p) for p in skip):
            continue
        d = os.path.join(table, 'cells', cell)
        if not os.path.isdir(d):
            out.append(f'{cell}: a record of no generated cell')
        elif cell not in bound:
            out.append(f'{cell}: its record is bound to no inputs (capture it)')
        elif bound[cell] != digest(d):
            out.append(f'{cell}: the record\'s inputs are not the cell\'s (capture {cell})')
    out += [f'{cell}: bound in inputs.tsv, named by no record' for cell in sorted(set(bound) - set(cells))]
    return out


def write(path, expected_text, table, oracle):
    cells = recorded(expected_text)
    with open(path, 'w') as fh:
        fh.write(HEADER + '\n' + ORACLE + oracle_text(oracle) + '\n' + ''.join(f'{c}\t{digest(os.path.join(table, "cells", c))}\n' for c in cells))
    return len(cells)


def write_staged(expected_path, expected_text, inputs_path, table, oracle):
    """A capture's two files written as one step: each written beside its place as `<file>.staged`, the binding
    checked against the staged records, then both moved into place. Any failure removes the staged files and raises:
    the tree keeps what it had."""
    staged = [expected_path + '.staged', inputs_path + '.staged']
    try:
        with open(staged[0], 'w') as fh:
            fh.write(expected_text)
        write(staged[1], expected_text, table, oracle)
        got = faults(open(staged[1]).read(), expected_text, table, oracle)
        if got:
            raise RuntimeError('the written binding fails its check: ' + '; '.join(got[:3]))
        os.replace(staged[0], expected_path)
        os.replace(staged[1], inputs_path)
    finally:
        for s in staged:
            if os.path.exists(s):
                os.remove(s)


def run_version(sc):
    """scalac's `-version` run: (exit status, its stdout and stderr), or (None, why) where it did not end."""
    try:
        r = subprocess.run(['java', '-XX:-UsePerfData', '-cp', sc, 'dotty.tools.dotc.Main', '-version'], capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + '\n' + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f'no answer: {e}'


BANNER = re.compile(r'^Scala compiler version (\S+) ', re.M)


def compiler_faults(oracle, sc, sl, run=run_version):
    """Where the compiler a capture is given is not its oracle's: scalac's `-version` ended with 0 and printed the
    oracle's banner as a line of its own (a JVM may print its own lines first, `Picked up JAVA_TOOL_OPTIONS`), and the
    library jar is the oracle's version's."""
    out = []
    code, said = run(sc)
    found = BANNER.search(said)
    if code != 0:
        out.append(f'scalac\'s -version ended with {code}: {said.strip()[:80]!r}')
    elif not found:
        out.append(f'scalac\'s -version printed no banner: {said.strip()[:80]!r}')
    elif found.group(1) != oracle['scalac']:
        out.append(f'scalac on the class path is version {found.group(1)}, not {oracle["scalac"]}')
    if os.path.basename(sl) != f'scala-library-{oracle["library"]}.jar':
        out.append(f'the library jar {os.path.basename(sl)!r} is not scala-library-{oracle["library"]}.jar')
    return out


def self_test_kinds():
    """Planted tables, bindings, compilers and staged writes, judged as planted: {kind: how many were planted}. Every
    kind's plants each fail one check alone (a check switched off leaves its kind's plant green, and the run fails);
    the controls (a table moved elsewhere, a JVM that logs before scalac's banner, the oracle's own compiler) pass."""
    kinds = {'sources': 0, 'oracle': 0, 'compiler': 0, 'library': 0, 'staged write': 0}
    root = tempfile.mkdtemp(prefix='inputs-self-test.')
    try:
        def table(where, edit=None, extra=None, rename=None):
            t = os.path.join(root, where)
            for cell, text in (('a', 'object A\n'), ('b', 'object B\n')):
                os.makedirs(os.path.join(t, 'cells', cell), exist_ok=True)
                name = rename if (rename and cell == 'a') else 'Test.scala'
                with open(os.path.join(t, 'cells', cell, name), 'w') as fh:
                    fh.write(edit if (edit and cell == 'a') else text)
            if extra:
                with open(os.path.join(t, 'cells', 'a', extra), 'w') as fh:
                    fh.write('object L\n')
            return t
        expected = '# head\na\trun\t1\na~twin\trun\t1\nb\trefused\t1:1: x\n'
        oracle = {'scalac': '3.8.4', 'library': '3.8.4', 'options': ['-color:never'], 'main': 'run'}
        t = table('captured')
        path = os.path.join(root, 'inputs.tsv')
        assert write(path, expected, t, oracle) == 2
        good = open(path).read()
        assert faults(good, expected, t, oracle) == [], faults(good, expected, t, oracle)
        assert faults(good, expected, table(os.path.join('elsewhere', 'deeper')), oracle) == []
        lines = good.splitlines(keepends=True)
        planted = [
            ('sources', good, expected, table('changed', edit='object A2\n'), oracle, "a: the record's inputs are not the cell's"),
            ('sources', good, expected, table('added', extra='Lib.scala'), oracle, "a: the record's inputs are not the cell's"),
            # The same bytes under another name: a digest of the bytes alone would not see it.
            ('sources', good, expected, table('renamed', rename='Main.scala'), oracle, "a: the record's inputs are not the cell's"),
            ('sources', good.replace(lines[2], ''), expected, t, oracle, 'a: its record is bound to no inputs'),
            ('sources', good + 'z\t0123456789abcdef\n', expected, t, oracle, 'z: bound in inputs.tsv, named by no record'),
            ('sources', good, expected + 'c\trun\t1\n', t, oracle, 'c: a record of no generated cell'),
            ('sources', good + 'b\t0123456789abcdef\n', expected, t, oracle, 'inputs.tsv:5: b bound twice'),
            ('sources', good + 'b\tnot-a-digest\n', expected, t, oracle, 'inputs.tsv:5: a malformed line'),
            # The oracle: the capture's option list changed with the records kept, its version, its library, its main,
            # and a binding that names none.
            ('oracle', good, expected, t, dict(oracle, options=['-color:never', '-explain']), 'the records were captured under another oracle'),
            ('oracle', good, expected, t, dict(oracle, scalac='3.8.3'), 'the records were captured under another oracle'),
            ('oracle', good, expected, t, dict(oracle, library='3.8.3'), 'the records were captured under another oracle'),
            ('oracle', good, expected, t, dict(oracle, main='Main'), 'the records were captured under another oracle'),
            ('oracle', good.replace(lines[1], ''), expected, t, oracle, 'inputs.tsv names no oracle'),
        ]
        for kind, text, exp, tab, orc, want in planted:
            got = faults(text, exp, tab, orc)
            assert any(g.startswith(want) for g in got), (kind, want, got)
            kinds[kind] += 1
        # A capture's kept records: the recaptured cells are left out of the check, the kept ones held to it.
        assert faults(good, expected, table('changed-a', edit='object A3\n'), oracle, skip=('a',)) == []
        assert faults(good, expected, table('changed-a2', edit='object A4\n'), oracle, skip=('b',))
        # The compiler a capture is given, its -version run planted: each fault alone, on the oracle's own jar.
        banner = 'Scala compiler version 3.8.4 -- Copyright 2002-2026, LAMP/EPFL\n'
        jar = '/x/scala-library-3.8.4.jar'
        def ran(code, text):
            return lambda sc: (code, text)
        assert compiler_faults(oracle, 'sc', jar, ran(0, banner)) == []
        assert compiler_faults(oracle, 'sc', jar, ran(0, 'Picked up JAVA_TOOL_OPTIONS: -Xlog:gc::none\n' + banner)) == []
        for code, text, want in ((0, banner.replace('3.8.4', '3.8.3'), 'is version 3.8.3'), (1, banner, 'ended with 1'),
                                 (0, 'Error: Could not find or load main class\n', 'printed no banner'),
                                 (None, 'no answer: timed out', 'ended with None')):
            got = compiler_faults(oracle, 'sc', jar, ran(code, text))
            assert len(got) == 1 and want in got[0], (want, got)
            kinds['compiler'] += 1
        got = compiler_faults(oracle, 'sc', '/x/scala-library-3.8.3.jar', ran(0, banner))
        assert len(got) == 1 and 'is not scala-library-3.8.4.jar' in got[0], got
        kinds['library'] += 1
        # The staged write: a binding that fails its check writes neither file; a good one writes both.
        target, binding = os.path.join(root, 'expected.tsv'), os.path.join(root, 'bound.tsv')
        open(target, 'w').write('kept\n')
        open(binding, 'w').write('kept\n')
        try:
            write_staged(target, expected + 'c\trun\t1\n', binding, t, oracle)
            raise AssertionError('a binding that fails its check was written')
        except RuntimeError:
            pass
        assert open(target).read() == 'kept\n' and open(binding).read() == 'kept\n'
        assert not [f for f in os.listdir(root) if f.endswith('.staged')]
        kinds['staged write'] += 1
        write_staged(target, expected, binding, t, oracle)
        assert open(target).read() == expected and faults(open(binding).read(), expected, t, oracle) == []
        kinds['staged write'] += 1
        assert all(n > 0 for n in kinds.values()), kinds
        return kinds
    finally:
        shutil.rmtree(root, ignore_errors=True)


def self_test():
    """The planted checks' count (self_test_kinds)."""
    return sum(self_test_kinds().values())


def main():
    a = sys.argv[1:]
    if a[:1] == ['--self-test']:
        kinds = self_test_kinds()
        print('inputs: self-test: planted by kind: ' + ', '.join(f'{k} {n}' for k, n in kinds.items()) + '; every kind judged as planted')
        return 0
    if len(a) >= 5 and a[0] == 'check':
        got = faults(open(a[1]).read() if os.path.exists(a[1]) else '', open(a[2]).read(), a[3], json.loads(a[4]), tuple(a[5:]))
        for f in got:
            print(f'inputs: FAULT {f}')
        return 1 if got else 0
    if len(a) == 5 and a[0] == 'write':
        n = write(a[1], open(a[2]).read(), a[3], json.loads(a[4]))
        print(f'inputs: {n} cells bound in {a[1]}')
        return 0
    if len(a) == 4 and a[0] == 'compiler':
        got = compiler_faults(json.loads(a[1]), a[2], a[3])
        for f in got:
            print(f'inputs: FAULT {f}')
        return 1 if got else 0
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.exit(main())
