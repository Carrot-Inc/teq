"""The JVMs a harness starts, each through this helper: with no performance data file and with the JVM's own logging on
stderr, so that what a harness records of a JVM's standard output is the program's alone. A JVM writes its warnings to
stdout by default: one whose pid another JVM's /tmp/hsperfdata file holds (two pid namespaces over one /tmp) prints
`[warning][perf,memops] Cannot use file ...` there before anything of the program's.
  FLAGS        the options every JVM takes: `-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr`.
  java(...)    the command `java <FLAGS> ...`;
  javac(...)   the command `javac -J<each of FLAGS> ...`;
  javap(...)   the command `javap -J<each of FLAGS> ...` (its standard output is a record: the descriptors);
  jar(...)     the command `jar -J<each of FLAGS> ...`;
  SCALA_CLI_RUN      `scala-cli run`'s options for the program's JVM, `--java-opt <each of FLAGS>` (run's option:
                     `scala-cli compile` refuses it);
  SCALA_CLI_COMPILE  `scala-cli compile`'s options for the compiler's JVM, `--javac-opt -J<option>` once per option,
                     in order (`-O -J...` reaches it too but drops the second -Xlog).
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
SCALA_CLI_RUN = [x for f in FLAGS for x in ('--java-opt', f)]
SCALA_CLI_COMPILE = [x for f in FLAGS for x in ('--javac-opt', f'-J{f}')]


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


TOOLS = r'(?:java|javac|javap|jar|scala-cli)'
# A command list starting with the tool's name or a path to it, `['java', ...]`, `['/usr/bin/java', ...]` (Python).
PY_LAUNCH = re.compile(r'''\[\s*['"](?:[^'"\s]*/)?''' + TOOLS + r'''['"]''')
# A shell command line starting with it, after a separator or one of the wrappers the suites use.
SH_LAUNCH = re.compile(r'''(?:^|[;&|(`]|\$\(|\b(?:timeout(?:\s+-k\s+\S+)?\s+\S+|taskset\s+-c\s+\S+|xargs(?:\s+-\S+)*|exec|env(?:\s+\w+=\S*)*|then|do|else|if|elif|while|until|!)\s)\s*(?:[^\s;&|()]*/)?''' + TOOLS + r'''(?=\s|$)''')
# A shell line through the helper (tests/support/jvm.sh: `"${JVM_JAVA[@]}"` and `"${JVM_JAVAC[@]}"` are quoted, no
# tool's name; `"${JVM_SCALA_CLI[@]}"` after scala-cli's command) or naming the tool as no command (a `command -v`
# check, a message).
SH_HELPED = re.compile(r'JVM_SCALA_CLI_(?:RUN|COMPILE)|command -v|which ')


def bypasses_in(name, text):
    """[(name, line number, line)] of the launches in `text` (a file named `name`) that do not go through the helper."""
    out = []
    shell = name.endswith('.sh') or text.startswith('#!/usr/bin/env bash') or text.startswith('#!/bin/bash')
    for n, line in enumerate(text.split('\n'), 1):
        code = line.split('#', 1)[0] if shell else line
        if not code.strip() or (not shell and code.lstrip().startswith('#')):
            continue
        if shell:
            # quoted text is no command (an echo's words)
            bare = re.sub(r'"[^"]*"|\'[^\']*\'', '""', code)
            if SH_LAUNCH.search(bare) and not SH_HELPED.search(code):
                out.append((name, n, line.strip()))
        elif PY_LAUNCH.search(code):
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
    outside = bypasses(suite_files(*dirs))
    assert not outside, 'JVM launches outside tests/support/jvm.py: ' + '; '.join(f'{f}:{k}' for f, k, _ in outside)
    return n + 1


def self_test():
    """Planted launches judged as planted, each beside its control. The count of them."""
    assert java('-cp', 'x', 'M')[:4] == ['java', '-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr']
    assert javac('-d', 'o')[:4] == ['javac', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert javap('-s')[:4] == ['javap', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert jar('cf')[:4] == ['jar', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_COMPILE == ['--javac-opt', '-J-XX:-UsePerfData', '--javac-opt', '-J-Xlog:disable', '--javac-opt', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_RUN == ['--java-opt', '-XX:-UsePerfData', '--java-opt', '-Xlog:disable', '--java-opt', '-Xlog:all=warning:stderr']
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
    elif sys.argv[1:2] == ['--check']:
        # the planted launches first: a scanner that finds none passes nothing
        self_test()
        if len(sys.argv) < 3:
            sys.exit('jvm: --check needs the suite\'s directories or files')
        found = bypasses(suite_files(*sys.argv[2:]))
        for name, n, line in found:
            print(f'jvm: {name}:{n}: a launch that does not go through tests/support/jvm.py: {line[:120]}')
        print(f'jvm: {len(found)} launches outside the helper')
        sys.exit(1 if found else 0)
    else:
        sys.exit('usage: jvm.py --self-test | --check <dir or file>...')
