"""tests/extension-members/jvm.py: the one way the table's runners start a JVM (java, javap, scala-cli), so that nothing a
JVM writes of its own enters a record. `-XX:-UsePerfData`: no /tmp/hsperfdata_<user>/<pid> file, so no warning when two
JVMs of one pid meet over one /tmp (pid namespaces side by side), which HotSpot writes to standard output. The unified
logging to stderr: `-Xlog:disable -Xlog:all=warning:stderr`. Not JAVA_TOOL_OPTIONS, which prints a line of its own.

scala-cli passes JVM options only to a program it runs (`run --java-opt`). Its compile and package JVMs' standard output
is never judged (a build's record is its exit status and its errors), but every scala-cli launch goes through here all
the same, so that one check (plant.sh's tool plants) covers every launch of the runners."""

JVM_FLAGS = ("-XX:-UsePerfData", "-Xlog:disable", "-Xlog:all=warning:stderr")


def java(*args):
    return ["java", *JVM_FLAGS, *map(str, args)]


def javap(*args):
    return ["javap", *(f"-J{f}" for f in JVM_FLAGS), *map(str, args)]


# scala-cli keeps one `-Xlog` option of those `--java-opt` gives (the first), so its program's JVM gets the logging off
# whole: no line of the JVM's own on any stream (seen 2 Dec: the JVM's input arguments printed by the program).
SCALA_CLI_JVM_FLAGS = ("-XX:-UsePerfData", "-Xlog:disable")


def scala_cli(verb, *args):
    """`scala-cli --power <verb> ...`; for `run`, the program's JVM takes SCALA_CLI_JVM_FLAGS (`--java-opt`)."""
    opts = [x for f in SCALA_CLI_JVM_FLAGS for x in ("--java-opt", f)] if verb == "run" else []
    return ["scala-cli", "--power", verb, *opts, *map(str, args)]
