#!/usr/bin/env python3
"""run.py <teq> <scala-library jar> [--all | cell-prefix ...]: tests/constants/run.sh's judge. By default the cells of the
twelve pairs (a declared singleton's inline val in an object, a companion and through an export) and one control of
every other kind, in an object; --all takes every cell of gen.py. For each cell and each target (jvm, js), one build at one worker and one at four workers under TEQ_FORCE_CONST=unpublished:<the cell's
constant> (TEQ_TYPER_THRESHOLD=0, so that the small program takes the four). A pair is one form where the two outputs
are the same bytes (the JVM's class files, each in order; JavaScript's file), or the same refusal at both counts. The
hook FORCED the schedule where its log line names two different threads and `met`.
THE SCHEDULE CANNOT ALWAYS BE FORCED, with the compiler right: the publishing worker holds the initialiser until
another thread asks for the constant, and where the workers' scheduling gives the definition and its reader to one
worker, no other thread asks and the hold ends at its bound, `not met` (on one processor half the builds do so, at a
bound of 5 s or of 20 s alike, so no bound mends it); a publication under the loader's lock is not held either.
A pair is a fault where it is not one form and tests/pending/constants.txt does not list it, or where it is listed and
one form (the list is to be updated). The race's cells (RACE: a declared singleton's inline val outside the top level)
are the ones the race reaches; one form there is a proof only where the hook forced the schedule. The two targets type
the same trees, so a race cell is proved where the schedule was forced at one of them: a race cell whose pairs are one
form and forced at neither is a fault ("forced at neither"), the bound on how often a schedule may go unforced; a
pair left unforced is named on its own line, with what the hook's log says. Two forms need no forcing: the second form
is the defect, met by the hook or by the race itself. Any other cell is a control: an inferred val's reader completes
the signature by typing the initialiser itself, so no other thread holds it and the hook has nothing to force.
Self-tests on planted logs and outputs first, each kind counted."""
import hashlib, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DEFAULT = ['inl-single-lib-object', 'inl-single-lib-companion', 'inl-single-lib-export', 'inl-single-loc-object',
           'inl-single-loc-companion', 'inl-single-loc-export', 'inl-lit-object', 'inl-infer-object', 'fin-infer-object',
           'fin-lit-object', 'fin-single-object', 'fin-single-lib-object', 'str-inl-object']
NAMES = {'inl-single-lib': 'b', 'inl-single-loc': 'c', 'inl-lit': 'd', 'inl-infer': 'e', 'fin-infer': 'f', 'fin-lit': 'g',
         'fin-single': 'h', 'fin-single-lib': 'k', 'str-inl': 's'}


def forced(log_text):
    """What the hook's log says of the schedule: (True, '') where a line names two different threads and `met`, else
    (False, why): no other thread asked within the bound, the hold under the loader's lock, or no line at all."""
    why = 'no hook line'
    for line in log_text.splitlines():
        f = line.split('\t')
        if len(f) >= 5 and f[0] == 'unpublished':
            if f[4] == 'met' and f[3] not in ('none', f[2]):
                return True, ''
            why = "held under the loader's lock" if 'loader' in f[4] else 'no other thread asked: one worker typed the definition and its reader'
    return False, why


def digest(path):
    h = hashlib.sha256()
    if os.path.isdir(path):
        for d, _, fs in sorted(os.walk(path)):
            for f in sorted(fs):
                p = os.path.join(d, f)
                h.update(os.path.relpath(p, path).encode())
                h.update(open(p, 'rb').read())
    else:
        h.update(open(path, 'rb').read())
    return h.hexdigest()[:16]


def race(cell):
    """A cell the race reaches: a declared singleton's inline val, outside the top level."""
    return cell.startswith('inl-single-') and not cell.endswith('-toplevel')


def judge(pairs, pending):
    """pairs: {(cell, target): (one_form, forced, why)}. The faults, as lines."""
    faults = []
    for key, (one, _, _) in sorted(pairs.items()):
        name = f'{key[0]} {key[1]}'
        if not one and name not in pending:
            faults.append(f'{name}: two forms, not listed')
        if one and name in pending:
            faults.append(f'{name}: one form, still listed')
    for cell in sorted({c for c, _ in pairs if race(c)}):
        mine = [(t, v) for (c, t), v in sorted(pairs.items()) if c == cell]
        if all(one and not hook for _, (one, hook, _) in mine):
            faults.append(f'{cell}: one form, the schedule forced at neither target (' + '; '.join(f'{t}: {why}' for t, (_, _, why) in mine) + ')')
    return faults


def unforced(pairs):
    """The race's pairs whose schedule was not forced, as lines: what they prove is the unforced schedule's."""
    return [f'{c} {t}: unforced on this run, {why}' for (c, t), (one, hook, why) in sorted(pairs.items()) if race(c) and not hook]


def selftest():
    kinds = {}

    def plant(kind, ok):
        assert ok, kind
        kinds[kind] = kinds.get(kind, 0) + 1
    plant('a log of one thread unforced', not forced('unpublished\tb\tThreadId(2)\tThreadId(2)\tmet\n')[0])
    plant('a log not met unforced', forced('unpublished\tb\tThreadId(2)\tnone\tnot met\n') == (False, 'no other thread asked: one worker typed the definition and its reader'))
    plant("a log under the loader's lock unforced", forced("unpublished\tb\tThreadId(2)\tnone\tnot met (under the loader's lock)\n") == (False, "held under the loader's lock"))
    plant('no log line unforced', forced('') == (False, 'no hook line'))
    plant('a met log forced (control)', forced('unpublished\tb\tThreadId(2)\tThreadId(5)\tmet\n') == (True, ''))
    race_cell, f, u = 'inl-single-lib-object', (True, True, ''), (True, False, 'no hook line')
    plant('two forms not listed', judge({('a', 'jvm'): (False, True, '')}, set()) == ['a jvm: two forms, not listed'])
    plant('one form still listed', judge({('a', 'jvm'): (True, True, '')}, {'a jvm'}) == ['a jvm: one form, still listed'])
    plant('a race cell forced at neither', judge({(race_cell, 'jvm'): u, (race_cell, 'js'): u}, set()) == [f'{race_cell}: one form, the schedule forced at neither target (js: no hook line; jvm: no hook line)'])
    plant('a race cell forced at one target (control)', judge({(race_cell, 'jvm'): f, (race_cell, 'js'): u}, set()) == [] and unforced({(race_cell, 'jvm'): f, (race_cell, 'js'): u}) == [f'{race_cell} js: unforced on this run, no hook line'])
    plant('two forms listed, unforced (control)', judge({(race_cell, 'jvm'): (False, False, 'x'), (race_cell, 'js'): f}, {f'{race_cell} jvm'}) == [])
    plant('a control cell unforced (control)', judge({('a', 'jvm'): u, ('a', 'js'): u}, set()) == [] and unforced({('a', 'jvm'): u}) == [])
    plant('two forms listed (control)', judge({('a', 'jvm'): (False, True, '')}, {'a jvm'}) == [])
    print('constants: self-test: ' + ', '.join(f'{k} {n}' for k, n in kinds.items()))


def build(teq, sl, src, w, target, out, extra):
    env = dict(os.environ, TEQ_THREADS=str(w), TEQ_TYPER_THRESHOLD='0', TEQ_NO_CACHE='1', **extra)
    files = [os.path.join(src, 'Defs.scala'), os.path.join(src, 'Use.scala')]
    cmd = [teq, 'compiler', 'build'] + files + (['--target', 'jvm', '--classpath', sl, '-o', out] if target == 'jvm' else ['-o', out])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
    return digest(out) if r.returncode == 0 else 'refused:' + hashlib.sha256((r.stdout + r.stderr).encode()).hexdigest()[:16]


def main():
    selftest()
    teq, sl = sys.argv[1], sys.argv[2]
    every = sys.argv[3:] == ['--all']
    prefixes = [] if every else sys.argv[3:]
    pending_path = os.path.join(ROOT, 'tests', 'pending', 'constants.txt')
    pending = {l.strip() for l in open(pending_path) if l.strip() and not l.startswith('#')} if os.path.exists(pending_path) else set()
    pairs = {}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, os.path.join(HERE, 'gen.py'), os.path.join(tmp, 'cells')], check=True, capture_output=True)
        for cell in sorted(os.listdir(os.path.join(tmp, 'cells', 'cells'))):
            if prefixes and not any(cell.startswith(p) for p in prefixes):
                continue
            if not prefixes and not every and cell not in DEFAULT:
                continue
            name = NAMES[re.sub(r'-(object|toplevel|companion|export)$', '', cell)]
            src = os.path.join(tmp, 'cells', 'cells', cell)
            for target in ('jvm', 'js'):
                ext = '' if target == 'jvm' else '.js'
                one = build(teq, sl, src, 1, target, os.path.join(tmp, f'{cell}-{target}-one{ext}'), {})
                log = os.path.join(tmp, f'{cell}-{target}.log')
                forced_out = build(teq, sl, src, 4, target, os.path.join(tmp, f'{cell}-{target}-forced{ext}'), {'TEQ_FORCE_CONST': f'unpublished:{name}', 'TEQ_FORCE_CONST_LOG': log})
                hook, why = forced(open(log).read()) if os.path.exists(log) else (False, 'no hook log')
                pairs[(cell, target)] = (one == forced_out, hook, why)
    faults = judge(pairs, pending)
    loose = unforced(pairs)
    two = sum(1 for one, _, _ in pairs.values() if not one)
    for line in loose:
        print('constants: ' + line)
    for f in faults:
        print('constants: ' + f)
    print(f'constants: {len(pairs)} pairs, {len(pairs) - two} one form, {two} two forms ({len(pending)} listed), {len(loose)} unforced, {len(faults)} faults')
    sys.exit(1 if faults else 0)


if __name__ == '__main__':
    main()
