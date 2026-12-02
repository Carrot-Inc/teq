#!/usr/bin/env python3
"""tests/using-second-try/capture.py [<prefix>...]: scalac 3.8.4's line of each cell of gen.py, written into
tests/using-second-try/expected.tsv (`<cell> run <the output's lines>` or `<cell> refused <L:C: the first message
line>`, tests/right-assoc/lines.py's forms). With prefixes, only the cells they name are captured again and the
others' lines are kept, each bound to its cell's sources as they are (inputs.tsv, tests/support/inputs.py). scalac is run as dotty.tools.dotc.Main over the cell's file, its jars from the coursier cache
(COURSIER_CACHE; SCALA_LIBRARY and SCALAC_CLASSPATH where set), JOBS cells at once (8); a cell's run is
`java -cp <out>:<scala-library> run`.
A compile or a run cut at its bound, a compile that ends other than by exit 1 with an error box, or a run that
crashes, is captured as such: the judge (run.py) takes no such line as an expectation and fails the run on it (the
oracle's own failure)."""
import concurrent.futures, os, pathlib, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'tests', 'right-assoc'))
import lines  # noqa: E402
sys.path.insert(0, os.path.join(REPO, 'tests', 'support'))
import inputs  # noqa: E402
INPUTS = os.path.join(HERE, 'inputs.tsv')

# The oracle, defined once: scalac's version and the library's, the options the capture gives scalac, the main class it
# runs. The capture's commands read these; inputs.tsv's header records them (tests/support/inputs.py).
SCALAC = '3.8.4'
OPTIONS = ['-color:never']
MAIN = 'run'
ORACLE = {'scalac': SCALAC, 'library': SCALAC, 'options': OPTIONS, 'main': MAIN}
M2 = pathlib.Path(os.environ.get('COURSIER_CACHE', str(pathlib.Path.home() / 'Library/Caches/Coursier/v1'))) / 'https/repo1.maven.org/maven2'
JARS = [f'org/scala-lang/scala3-compiler_3/{SCALAC}/scala3-compiler_3-{SCALAC}.jar', f'org/scala-lang/scala3-interfaces/{SCALAC}/scala3-interfaces-{SCALAC}.jar',
        f'org/scala-lang/tasty-core_3/{SCALAC}/tasty-core_3-{SCALAC}.jar', f'org/scala-lang/scala3-library_3/{SCALAC}/scala3-library_3-{SCALAC}.jar',
        'org/scala-lang/modules/scala-asm/9.9.0-scala-1/scala-asm-9.9.0-scala-1.jar', 'org/scala-sbt/compiler-interface/1.10.7/compiler-interface-1.10.7.jar',
        f'org/scala-lang/scala-library/{SCALAC}/scala-library-{SCALAC}.jar', 'org/scala-sbt/util-interface/1.10.7/util-interface-1.10.7.jar']


def main():
    # A record is scalac's answer, not the JVM environment's: options a JVM takes from the environment (a log to stdout
    # among them) reach neither scalac nor a run.
    for v in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        os.environ.pop(v, None)
    prefixes = sys.argv[1:]
    sl = os.environ.get('SCALA_LIBRARY') or str(M2 / JARS[6])
    sc = os.environ.get('SCALAC_CLASSPATH') or ':'.join(str(M2 / j) for j in JARS)
    missing = [j for j in sc.split(':') + [sl] if not os.path.isfile(j)]
    if missing:
        print(f'using-second-try capture: no scalac {SCALAC}: ' + ', '.join(missing))
        return 1
    wrong = inputs.compiler_faults(ORACLE, sc, sl)
    if wrong:
        print('using-second-try capture: ' + '; '.join(wrong) + '; nothing written')
        return 1
    work = tempfile.mkdtemp(prefix='ust-capture.')
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, 'gen.py'), os.path.join(work, 't')], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout + r.stderr)
            return 1
        cells = [l.split('\t')[0] for l in open(os.path.join(work, 't', 'cells.tsv')) if l.strip()]
        path = os.path.join(HERE, 'expected.tsv')
        kept = {}
        # A kept record (one the prefixes leave out) must be bound to its cell's sources as they are now: one whose
        # sources moved is captured again, never carried.
        if prefixes and os.path.exists(path):
            stale = inputs.faults(open(INPUTS).read() if os.path.exists(INPUTS) else '', open(path).read(), os.path.join(work, 't'), ORACLE, tuple(prefixes))
            if stale:
                for f in stale:
                    print(f'using-second-try capture: FAULT {f}')
                print('using-second-try capture: kept records are not bound to their sources; nothing written')
                return 1
            for l in open(path).read().splitlines():
                if l and not l.startswith('#'):
                    kept[l.split('\t')[0]] = l
        out = {}
        todo = []
        for cell in cells:
            if prefixes and not any(cell.startswith(p) for p in prefixes):
                if cell in kept:
                    out[cell] = kept[cell]
                continue
            todo.append(cell)

        def one(cell):
            src = os.path.join(work, 't', 'cells', cell, 'Test.scala')
            classes = os.path.join(work, 'o', cell)
            os.makedirs(classes)
            try:
                c = subprocess.run(['java', '-XX:-UsePerfData', '-cp', sc, 'dotty.tools.dotc.Main'] + OPTIONS + ['-classpath', sl, '-d', classes, src],
                                   capture_output=True, text=True, timeout=300)
            except subprocess.TimeoutExpired:
                return f'{cell}\ttimeout\t'
            # A refusal is exit 1 with an error box; any other end is scalac's own failure, no expectation.
            if c.returncode != 0:
                text = c.stdout + c.stderr
                if c.returncode == 1 and re.search(r'^-- (?:\[E\d+\] )?.*Error: ', text, re.M):
                    return lines.refused_line(cell, text)
                return f'{cell}\tcrash {c.returncode}\t' + (text.strip().splitlines() or [''])[0][:160]
            try:
                p = subprocess.run(['java', '-XX:-UsePerfData', '-cp', classes + ':' + sl, MAIN], capture_output=True, text=True, timeout=60)
                return lines.run_line(cell, p.stdout, p.returncode)
            except subprocess.TimeoutExpired:
                return f'{cell}\ttimeout\t'
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('JOBS', '8'))) as ex:
            for cell, line in zip(todo, ex.map(one, todo)):
                out[cell] = line
        text = f'# tests/using-second-try/capture.py writes this file: scalac {SCALAC}\'s line of each cell of gen.py.\n'
        text += ''.join(out[cell] + '\n' for cell in cells if cell in out)
        # The records and their binding are written as one step (inputs.write_staged): a failure writes neither.
        inputs.write_staged(path, text, INPUTS, os.path.join(work, 't'), ORACLE)
        print(f'using-second-try capture: {len(out)} lines of {len(cells)} cells')
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
