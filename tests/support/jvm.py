"""The JVMs a harness starts, each through this helper: with no performance data file and with the JVM's own logging on
stderr, so that what a harness records of a JVM's standard output is the program's alone. A JVM writes its warnings to
stdout by default: one whose pid another JVM's /tmp/hsperfdata file holds (two pid namespaces over one /tmp) prints
`[warning][perf,memops] Cannot use file ...` there before anything of the program's.
  FLAGS        the options every JVM takes: `-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr`.
  java(...)    the command `java <FLAGS> ...`;
  javac(...)   the command `javac -J<each of FLAGS> ...`;
  javap(...)   the command `javap -J<each of FLAGS> ...` (its standard output is a record: the descriptors);
  jar(...)     the command `jar -J<each of FLAGS> ...`;
  SCALA_CLI_RUN      `scala-cli run`'s options for the program's JVM: `--java-opt -XX:-UsePerfData` and `--java-opt
                     @tests/support/jvm-log.opts`, an argument file the program's java expands into the two -Xlog
                     options. scala-cli keeps only the first -Xlog of those `--java-opt` gives (seen on JDK 24.0.2 and
                     Temurin 21.0.12 with scala-cli 1.17.1: the program's JVM held `-XX:-UsePerfData -Xlog:disable`
                     alone), and through the file it holds all three. It is run's option: `scala-cli compile` refuses it;
  SCALA_CLI_COMPILE  `scala-cli compile`'s options for the compiler's JVM: `--server=false`, then `--javac-opt
                     -J<option>` once per option, in order. Under scala-cli's default server the compiler runs in
                     Bloop's JVM, which none of them reaches, so the form carries `--server=false` itself (`-O -J...`
                     reaches the compiler too but drops the second -Xlog). `--compile-probe` is the cell: a macro
                     reports its compiler JVM's input arguments, which must hold all of FLAGS.
scala-cli also starts a `java -version` of its own that takes no option of its command line: it cannot be flagged
here, and nothing works around it.
The environment's JVM options (JAVA_TOOL_OPTIONS, _JAVA_OPTIONS, JDK_JAVA_OPTIONS) are no way to pass them: a JVM that
reads one prints it on stderr first. `cleared_env()` is the environment without them.
`bypasses(paths)` names each launch of java, javac, javap, jar or scala-cli in the files that does not go through the helper (a
command list or a shell command line starting with the tool's name), for a suite's self-test: `python3 jvm.py --check
<the suite's directories or files>` (or `suite_self_test` in a suite's own self-test) judges the planted launches
first, then fails on any such launch; `--self-test` judges the planted ones alone."""
import os, re, sys

FLAGS = ['-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr']
ENV_OPTIONS = ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS')
LOG_OPTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jvm-log.opts')
SCALA_CLI_RUN = ['--java-opt', FLAGS[0], '--java-opt', '@' + LOG_OPTIONS]
SCALA_CLI_COMPILE = ['--server=false'] + [x for f in FLAGS for x in ('--javac-opt', f'-J{f}')]


def java(*args):
    return ['java', *FLAGS, *args]


def javac(*args):
    return ['javac', *(f'-J{f}' for f in FLAGS), *args]


def javap(*args):
    return ['javap', *(f'-J{f}' for f in FLAGS), *args]


def jar(*args):
    return ['jar', *(f'-J{f}' for f in FLAGS), *args]


def cleared_env(env=None):
    """`env` (the process's environment by default) without the JVM options it would read."""
    return {k: v for k, v in (os.environ if env is None else env).items() if k not in ENV_OPTIONS}


TOOLS = ('java', 'javac', 'javap', 'jar', 'scala-cli')
# Where a shell command begins: the line's start, a separator, a subshell, a substitution, a keyword before a command.
SH_SPLIT = re.compile(r'\|\||&&|[;&|(`]|\$\(|\b(?:then|do|else|if|elif|while|until)\b|!(?=\s)')
# The wrappers the suites put before a command: what follows them is the command.
SH_WRAPPER = re.compile(r'^\s*(?:(?:timeout(?:\s+-k\s+\S+)?\s+\S+|taskset\s+-c\s+\S+|xargs(?:\s+-\S+)*|exec|nice(?:\s+-n\s+\S+)?|env(?:\s+-u\s+\S+|\s+\w+=\S*)*|\w+=\S*)\s+)+')


def sh_launches(code):
    """The JVM tools the shell line `code` runs, one per command that names one at its executable position: a
    command word that is a tool's name or a path to it, after the wrappers. A command that goes through the helper
    (`"${JVM_JAVA[@]}"`, a jvm_ function, scala-cli with the helper's options) or names the tool as data (`command -v`,
    `which`, an echo's words, a quoted string) is none; each exemption covers its own command alone."""
    out = []
    # quoted text is no command (an echo's words); the helper's arrays are quoted too
    bare = re.sub(r'"[^"]*"|\'[^\']*\'', '""', code)
    raw_segments = SH_SPLIT.split(code)
    for i, seg in enumerate(SH_SPLIT.split(bare)):
        rest = SH_WRAPPER.sub('', seg).strip()
        if not rest:
            continue
        word = rest.split()[0]
        name = word.rsplit('/', 1)[-1]
        if name not in TOOLS:
            continue
        if name == 'scala-cli' and re.search(r'JVM_SCALA_CLI_(?:RUN|COMPILE)', raw_segments[i] if i < len(raw_segments) else seg):
            continue
        out.append(name)
    return out


def py_launches(text):
    """[(line, tool)] of the command lists in the Python source `text`: a list whose first element is a tool's name
    (or a path to it) and that is a command, not data: it has an argument after the tool that is no tool's name, or
    it is the left operand of a `+` that builds a command. A list of tools' names (`["java", "javac"]`) is data."""
    import ast
    out = []
    tree = ast.parse(text)
    adds = {id(n.left) for n in ast.walk(tree) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add)}
    for n in ast.walk(tree):
        if not isinstance(n, ast.List) or not n.elts:
            continue
        first = n.elts[0]
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            continue
        tool = first.value.rsplit('/', 1)[-1]
        if tool not in TOOLS:
            continue
        rest = n.elts[1:]
        data = rest and all(isinstance(e, ast.Constant) and isinstance(e.value, str) and e.value.rsplit('/', 1)[-1] in TOOLS for e in rest)
        if data or (not rest and id(n) not in adds):
            continue
        out.append((n.lineno, tool))
    return out


def bypasses_in(name, text):
    """[(name, line number, line)] of the launches in `text` (a file named `name`) that do not go through the helper.
    A Python source that does not parse is refused (a fault, not a pass)."""
    out = []
    shell = name.endswith('.sh') or text.startswith('#!/usr/bin/env bash') or text.startswith('#!/bin/bash')
    lines = text.split('\n')
    if not shell:
        try:
            found = py_launches(text)
        except SyntaxError as e:
            raise SystemExit(f'jvm: {name}: not Python the checker can read: {e}')
        return [(name, k, lines[k - 1].strip()) for k, _ in found]
    for n, line in enumerate(lines, 1):
        code = line.split('#', 1)[0]
        if code.strip() and sh_launches(code):
            out.append((name, n, line.strip()))
    return out


def bypasses(paths):
    """The launches that do not go through the helper in the files `paths` (this helper itself and jvm.sh excepted)."""
    out = []
    for p in paths:
        if os.path.basename(p) in ('jvm.py', 'jvm.sh'):
            continue
        with open(p, encoding='utf-8', errors='surrogateescape') as fh:
            out += bypasses_in(p, fh.read())
    return out


def suite_files(*dirs):
    """The .py and .sh files under `dirs`, sorted."""
    out = []
    for d in dirs:
        if os.path.isfile(d):
            out.append(d)
            continue
        for root, _, files in os.walk(d):
            out += [os.path.join(root, f) for f in files if f.endswith(('.py', '.sh'))]
    return sorted(out)


def suite_self_test(*dirs):
    """For a suite's self-test: the planted launches judged (`self_test`), then the suite's files under `dirs` held
    to the helper, an AssertionError naming each launch outside it. The count of what was judged."""
    n = self_test()
    assert dirs and all(os.path.exists(d) for d in dirs), f'jvm: no such input among {dirs}'
    files = suite_files(*dirs)
    assert files, f'jvm: no .py or .sh file under {dirs}: a check that looked at nothing is no pass'
    outside = bypasses(files)
    assert not outside, 'JVM launches outside tests/support/jvm.py: ' + '; '.join(f'{f}:{k}' for f, k, _ in outside)
    return n + 1


def self_test():
    """Planted launches judged as planted, each beside its control. The count of them."""
    assert java('-cp', 'x', 'M')[:4] == ['java', '-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr']
    assert javac('-d', 'o')[:4] == ['javac', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert javap('-s')[:4] == ['javap', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert jar('cf')[:4] == ['jar', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_COMPILE == ['--server=false', '--javac-opt', '-J-XX:-UsePerfData', '--javac-opt', '-J-Xlog:disable', '--javac-opt', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_RUN == ['--java-opt', '-XX:-UsePerfData', '--java-opt', '@' + LOG_OPTIONS]
    assert open(LOG_OPTIONS).read().split() == FLAGS[1:], 'jvm-log.opts holds the two -Xlog options of FLAGS'
    assert 'JAVA_TOOL_OPTIONS' not in cleared_env({'JAVA_TOOL_OPTIONS': '-Xlog:gc', 'PATH': '/bin'})
    red = [
        ('a.py', "r = subprocess.run(['java', '-cp', cp, 'Main'])"),
        ('a.py', 'cmd = ["javac", "-d", out] + files'),
        ('a.py', "bounded(['java'] + RUN_JAVA + ['-cp', cp, RUN_CLASS], work, 60)"),
        ('a.sh', 'timeout 300 java -cp "$SC" dotty.tools.dotc.Main'),
        ('a.sh', 'java -cp "$d/sc:$SL" run > "$d/run.out"'),
        ('a.sh', 'if javac -d out J.java; then'),
        ('a.sh', 'out=$(scala-cli run x.scala)'),
        ('a.sh', 'scala-cli compile --server=false x.scala'),
        ('a.py', "subprocess.run(['jar', 'cf', 'x.jar', '-C', 'out', '.'])"),
        ('a.sh', 'timeout -k 10 60 java -version'),
        ('a.py', "subprocess.run(['/usr/lib/jvm/bin/java', '-version'])"),
        ('a.sh', '"$JAVA_HOME"/bin/java -cp x Main'),
        ('a.sh', '/usr/bin/javac -d out J.java'),
        ('a.py', "bounded(['javap', '-s', '-p'] + classes, 120)"),
        ('a.sh', 'find . -name "*.class" -print0 | xargs -0 -r javap -s -p > out.txt'),
        # an exemption covers its own command alone: the launch beside a `command -v` check is one
        ('a.sh', 'command -v java >/dev/null && java -version'),
        ('a.sh', 'which javac > /dev/null; javac -d out J.java'),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" x.scala && scala-cli compile y.scala'),
        ('a.py', "cmd = ['java', '-version']"),
        ('a.py', "run(['scala-cli'] + args)"),
    ]
    green = [
        ('a.py', "r = subprocess.run(jvm.java('-cp', cp, 'Main'))"),
        ('a.py', "# ['java', '-cp'] in a comment"),
        ('a.py', "JAVA_HOME = os.path.dirname(shutil.which('java'))"),
        ('a.sh', 'timeout 300 "${JVM_JAVA[@]}" -cp "$SC" dotty.tools.dotc.Main'),
        ('a.sh', 'if timeout 300 "${JVM_JAVAC[@]}" -d out J.java; then'),
        ('a.sh', 'jvm_java -version'),
        ('a.sh', 'find . -print0 | xargs -0 -r "${JVM_JAVAP[@]}" -s -p > out.txt'),
        ('a.sh', 'command -v javac > /dev/null || missing+=("javac")'),
        ('a.sh', 'echo "java-reader: missing java"'),
        ('a.sh', '# java -cp in a comment'),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" x.scala'),
        ('a.sh', 'scala-cli compile "${JVM_SCALA_CLI_COMPILE[@]}" x.scala'),
        # data is no launch: a list of the tools' names, a name in a string
        ('a.py', 'SUPPORTED = ["java", "javac"]'),
        ('a.py', 'TOOLS = ("java", "jar")'),
        ('a.py', "print('run java -cp to see it')"),
        ('a.sh', 'command -v java >/dev/null && jvm_java -version'),
    ]
    for name, line in red:
        assert bypasses_in(name, line), ('not found', line)
    for name, line in green:
        assert not bypasses_in(name, line), ('found', line)
    return 7 + len(red) + len(green)


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        n = self_test()
        print(f'jvm: self-test: {n} of {n} planted launches and helpers judged as planted')
    elif sys.argv[1:] == ['--compile-probe']:
        # The cell that SCALA_CLI_COMPILE reaches the compiler's JVM: a macro reports that JVM's input arguments.
        import shutil, subprocess, tempfile
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, 'Probe.scala'), 'w') as f:
                f.write('import scala.quoted.*\nobject Probe {\n  inline def args: String = ${ impl }\n'
                        '  def impl(using Quotes): Expr[String] = {\n'
                        '    val s = java.lang.management.ManagementFactory.getRuntimeMXBean.getInputArguments.toString\n'
                        '    quotes.reflect.report.warning("COMPILER_ARGS=" + s)\n    Expr(s)\n  }\n}\n')
            with open(os.path.join(d, 'Main.scala'), 'w') as f:
                f.write('object Main { val args = Probe.args }\n')
            r = subprocess.run(['scala-cli', 'compile', '-S', '3.8.4', *SCALA_CLI_COMPILE, d], capture_output=True, text=True,
                               timeout=600, env=cleared_env())
            seen = re.search(r'COMPILER_ARGS=\[([^\]]*)\]', r.stdout + r.stderr)
            if not seen:
                sys.exit(f'jvm: --compile-probe: no COMPILER_ARGS in scala-cli\'s output (exit {r.returncode}): {(r.stdout + r.stderr)[-400:]}')
            args = [a.strip() for a in seen.group(1).split(',')]
            lacking = [f for f in FLAGS if f not in args]
            print(f'jvm: --compile-probe: the compiler JVM holds {args}')
            sys.exit(f'jvm: --compile-probe: the compiler JVM lacks {lacking}' if lacking else 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    elif sys.argv[1:2] == ['--check']:
        # the planted launches first: a scanner that finds none passes nothing
        self_test()
        if len(sys.argv) < 3:
            sys.exit('jvm: --check needs the suite\'s directories or files')
        missing = [p for p in sys.argv[2:] if not os.path.exists(p)]
        if missing:
            sys.exit('jvm: --check: no such input: ' + ' '.join(missing))
        files = suite_files(*sys.argv[2:])
        if not files:
            sys.exit('jvm: --check read no .py or .sh file under ' + ' '.join(sys.argv[2:]) + ': a check that looked at nothing is no pass')
        found = bypasses(files)
        for name, n, line in found:
            print(f'jvm: {name}:{n}: a launch that does not go through tests/support/jvm.py: {line[:120]}')
        print(f'jvm: {len(found)} launches outside the helper')
        sys.exit(1 if found else 0)
    else:
        sys.exit('usage: jvm.py --self-test | --check <dir or file>... | --compile-probe')
