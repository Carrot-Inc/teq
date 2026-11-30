#!/usr/bin/env python3
"""tests/using-second-try/capture.py [<prefix>...]: scalac 3.8.4's line of each cell of gen.py, written into
tests/using-second-try/expected.tsv (`<cell> run <the output's lines>` or `<cell> refused <L:C: the first message
line>`, tests/right-assoc/lines.py's forms). With prefixes, only the cells they name are captured again and the
others' lines are kept. scalac is run as dotty.tools.dotc.Main over the cell's file, its jars from the coursier cache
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

M2 = pathlib.Path(os.environ.get('COURSIER_CACHE', str(pathlib.Path.home() / 'Library/Caches/Coursier/v1'))) / 'https/repo1.maven.org/maven2'
JARS = ['org/scala-lang/scala3-compiler_3/3.8.4/scala3-compiler_3-3.8.4.jar', 'org/scala-lang/scala3-interfaces/3.8.4/scala3-interfaces-3.8.4.jar',
        'org/scala-lang/tasty-core_3/3.8.4/tasty-core_3-3.8.4.jar', 'org/scala-lang/scala3-library_3/3.8.4/scala3-library_3-3.8.4.jar',
        'org/scala-lang/modules/scala-asm/9.9.0-scala-1/scala-asm-9.9.0-scala-1.jar', 'org/scala-sbt/compiler-interface/1.10.7/compiler-interface-1.10.7.jar',
        'org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar', 'org/scala-sbt/util-interface/1.10.7/util-interface-1.10.7.jar']


def main():
    prefixes = sys.argv[1:]
    sl = os.environ.get('SCALA_LIBRARY') or str(M2 / JARS[6])
    sc = os.environ.get('SCALAC_CLASSPATH') or ':'.join(str(M2 / j) for j in JARS)
    missing = [j for j in sc.split(':') + [sl] if not os.path.isfile(j)]
    if missing:
        print('using-second-try capture: no scalac 3.8.4: ' + ', '.join(missing))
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
        if prefixes and os.path.exists(path):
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
                c = subprocess.run(['java', '-XX:-UsePerfData', '-cp', sc, 'dotty.tools.dotc.Main', '-color:never', '-classpath', sl, '-d', classes, src],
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
                p = subprocess.run(['java', '-XX:-UsePerfData', '-cp', classes + ':' + sl, 'run'], capture_output=True, text=True, timeout=60)
                return lines.run_line(cell, p.stdout, p.returncode)
            except subprocess.TimeoutExpired:
                return f'{cell}\ttimeout\t'
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('JOBS', '8'))) as ex:
            for cell, line in zip(todo, ex.map(one, todo)):
                out[cell] = line
        with open(path, 'w') as f:
            f.write('# tests/using-second-try/capture.py writes this file: scalac 3.8.4\'s line of each cell of gen.py.\n')
            for cell in cells:
                if cell in out:
                    f.write(out[cell] + '\n')
        print(f'using-second-try capture: {len(out)} lines of {len(cells)} cells')
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
