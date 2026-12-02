"""The plants of the options every JVM of a table is started with (tests/support/program_observation.py, `jvm` and
`held`): each tool's command without them ends its runner by name before the tool starts (the control, the command
`jvm` builds, runs); and Scala CLI hands the JVM it starts for its compiler the options a table's own command names
(the control, the same command with one option taken out, is red by the plant's line)."""
import os
from pathlib import Path
import shlex
import shutil
import sys
from unittest.mock import patch

import program_observation
from program_observation import JVM_OPTIONS, JVM_WORDS

REFUSED = "JVM started without its options"
REACHED = "scalac's JVM without an option"
KINDS = (REFUSED, REACHED)
SECONDS = 300

# A runner of its own: it loads the launcher and starts one tool, by `jvm`'s command or by the bare one.
RUNNER = r"""
import subprocess, sys
sys.path[:0] = [sys.argv[1]]
import program_observation
tool, form, probe = sys.argv[2:5]
command = program_observation.jvm(tool, probe) if form == "jvm" else [tool, probe]
sys.exit(subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode)
"""
# A process that starts the command it is handed and does not load the launcher: the control's command is one that
# `held` refuses.
BARE = "import subprocess, sys; sys.exit(subprocess.run(sys.argv[1:]).returncode)"
PROBES = {"java": "-version", "javac": "-version", "javap": "-version", "jar": "--version", "scala-cli": "--version"}


def started(tool, form):
    status, timed_out, stdout, stderr = program_observation.bounded(
        [sys.executable, "-c", RUNNER, str(Path(__file__).resolve().parent), tool, form, PROBES[tool]], SECONDS)
    if timed_out:
        raise ValueError(f"jvm plant: the runner that starts {tool} met its bound")
    return status, stderr.decode()


def refused():
    for tool, words in JVM_WORDS.items():
        status, stderr = started(tool, "bare")
        if status != 1 or not stderr.startswith(f"program_observation: {tool} started without {' '.join(words)}: "):
            raise ValueError(f"jvm plant: {tool} without its options was not refused by name: exit {status}: "
                             f"{stderr[-300:]}")
        # Scala CLI's command as `jvm` builds it is the other plant's: its options belong to a subcommand.
        if tool != "scala-cli":
            status, stderr = started(tool, "jvm")
            if status or stderr:
                raise ValueError(f"jvm plant: {tool} by `jvm`'s command ended {status}: {stderr[-300:]}")
    print(f"plant {REFUSED}: {', '.join(JVM_WORDS)} each end their runner by name; java, javac, javap and jar by "
          f"`jvm`'s command run")
    yield REFUSED


def logged(directory):
    """A Java home whose `java` writes its arguments to a log and becomes the java at hand."""
    java = shutil.which("java")
    home, log = directory / "home", directory / "started.log"
    (home / "bin").mkdir(parents=True)
    release = Path(os.path.realpath(java)).parents[1] / "release"
    if release.is_file():
        shutil.copy(release, home / "release")
    stand_in = home / "bin" / "java"
    stand_in.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {shlex.quote(str(log))}\n"
                        f"exec {shlex.quote(java)} \"$@\"\n")
    stand_in.chmod(0o755)
    return home, log


def compiled(command, home, log, cwd, bare=False):
    """The JVMs a compile started through the logging java, but the `java -version` Scala CLI starts by itself:
    each one's arguments as one line."""
    log.write_text("")
    args = [sys.executable, "-c", BARE, *command] if bare else command
    with patch.dict(os.environ, JAVA_HOME=str(home), PATH=str(home / "bin") + os.pathsep + os.environ["PATH"]):
        status, timed_out, stdout, stderr = program_observation.bounded(args, SECONDS, cwd)
    if status or timed_out:
        raise ValueError(f"jvm plant: the compile ended {status}{' at its bound' if timed_out else ''}: "
                         f"{(stdout + stderr).decode()[-500:]}")
    lines = [line for line in log.read_text().splitlines() if line != "-version"]
    if not lines:
        raise ValueError("jvm plant: the compile started no JVM through the java at hand")
    return lines


def judged(lines):
    prefix = " ".join(JVM_OPTIONS) + " "
    for line in lines:
        if not line.startswith(prefix):
            raise ValueError(f"a JVM of the compile was started without {prefix.rstrip()}: java {line[:120]}")


def taken_out(command):
    """The command without its last option: as two words of the command, or inside a word that is a script."""
    pair = list(JVM_WORDS["scala-cli"][-2:])
    for at in range(len(command) - 1):
        if command[at:at + 2] == pair:
            return command[:at] + command[at + 2:]
    text = " " + " ".join(pair)
    if sum(word.count(text) for word in command) != 1:
        raise ValueError(f"jvm plant: the compile's command does not name {' '.join(pair)} once")
    return [word.replace(text, "") for word in command]


def reached(directory, compile, cwd):
    directory.mkdir()
    source = directory / "A.scala"
    source.write_text("object A\n")
    home, log = logged(directory)
    commands = []
    for name in ("plant", "control"):
        work = directory / name
        work.mkdir()
        commands.append([str(word) for word in compile(work, work / "classes", source)])
    lines = compiled(commands[0], home, log, cwd)
    try:
        judged(lines)
    except ValueError as refusal:
        raise ValueError(f"jvm plant: {refusal}") from refusal
    try:
        judged(compiled(taken_out(commands[1]), home, log, cwd, bare=True))
    except ValueError as refusal:
        print(f"plant {REACHED}: {len(lines)} JVM of the table's own compile begins with {' '.join(JVM_OPTIONS)}; "
              f"{JVM_WORDS['scala-cli'][-1]} taken out of the command: {refusal}")
        yield REACHED
    else:
        raise ValueError("jvm plant: the compile without an option of its command also started its JVM with every one")


def plants(directory, compile, cwd=None):
    """`compile(work, dest, source)` is the table's own command that compiles one source into `dest`, `work` an
    empty directory of its own."""
    yield from refused()
    yield from reached(directory, compile, cwd)
