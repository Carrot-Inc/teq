"""What a compiler and a JVM did for one program of a batch: the stages a table binds a listed line to.

A stage leads a session of its own, and where it is ended (at its bound, or with its runner) every process of that
session is ended, a descendant that made a process group of its own among them; a session that is not empty after
its kill is an error naming what is left (`SessionLeft`). The limit: a descendant that leaves the session by `setsid`
is not reached, and no stage of the tables does so. Sessions are read from `/proc` and their members signalled
through descriptors of the processes: the module loads on Linux alone and says so elsewhere."""
import atexit
import hashlib
import json
import os
import resource
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
from dotty import read_teq_diagnostics
from harness import scalac_diagnostics
from matrix_records import exact_ids, parse
from recorded_stderr import COLOUR, recorded_stderr


def named(text, roots):
    """`roots` gives each directory its token, as in `{"$WORK": work}`; a directory inside another comes first."""
    for token, root in roots.items():
        text = text.replace(str(root) + "/", token + "/")
    return text


# Seconds a stage's streams are read once its session has been killed at its bound: what the pipes still hold is
# read at once, and a descendant that left the session may hold them open for as long as it lives.
DRAIN = 0.5
# The processes of the stages running now. Each leads a session of its own, which an outer bound on the runner (a
# signal to the runner's group) does not reach: the runner ends them as it is ended.
LIVE = set()


def bounded(args, limit, cwd=None):
    """The tables' one launcher: one process in a session of its own, with the runner's soft core limit of zero
    (`no_core`), its streams read until both end or `limit` seconds pass. At the bound every process of the session
    is killed and the process reaped (`SessionLeft` where one could not be); the result is the exit, whether the
    bound fell, and the streams as far as they were read. A stage that ends by itself is reaped as its streams end:
    a descendant holding them keeps the stage running until its bound, and one that let them go is left as it is."""
    with subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as proc:
        LIVE.add(proc)
        try:
            stdout, stderr = proc.communicate(timeout=limit)
            return proc.returncode, False, stdout, stderr
        except subprocess.TimeoutExpired:
            end_stage(proc)
            try:
                stdout, stderr = proc.communicate(timeout=DRAIN)
            except subprocess.TimeoutExpired as held:
                stdout, stderr = held.stdout or b"", held.stderr or b""
            return proc.returncode, True, stdout, stderr
        except BaseException:
            end_stage(proc)
            raise
        finally:
            LIVE.discard(proc)


def end_stage(proc):
    """The stage's session ended, then its process reaped."""
    kill_session(proc)
    proc.wait()


class SessionLeft(RuntimeError):
    """Processes of a stage's session that the launcher's kill did not end."""


# A session's sweep: the seconds a killed session has to be empty (the kernel tears a killed process down in its own
# time, a JVM's heap under load in more than a moment), and the pause between two readings, doubled up to its most.
SWEEP_SECONDS = 10
SWEEP_PAUSE = 0.01
SWEEP_PAUSE_MOST = 0.1


def kill_session(proc):
    """SIGKILL to the stage's group and to every other process of its session, until none is left; `SessionLeft`,
    naming them, where some are after `SWEEP_SECONDS`."""
    # Until the stage's process is reaped its id names its group and its session and no other: each is signalled
    # only while it is not. A stage reaped between the check and the signal (its own thread's wait, while `end_live`
    # runs from a signal's handler or at exit) has no group left, which is the state this reaches; the members of
    # its session that it leaves keep its id from being any other session's.
    if proc.returncode is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    pause = SWEEP_PAUSE
    deadline = time.monotonic() + SWEEP_SECONDS
    while proc.returncode is None:
        left = members(proc.pid)
        if not left:
            return
        if time.monotonic() > deadline:
            raise SessionLeft(f"program_observation: the processes {', '.join(map(str, left))} of a stage's session "
                              f"were left {SWEEP_SECONDS} s after its kill")
        for pid in left:
            end_member(pid, proc.pid)
        time.sleep(pause)
        pause = min(2 * pause, SWEEP_PAUSE_MOST)


def end_member(pid, session):
    """SIGKILL to the process `pid` while it is of `session`, through a descriptor of the process: a member's id is
    read a moment before the signal, and one that the system gave to another process since is not signalled."""
    try:
        held = os.pidfd_open(pid)
    except ProcessLookupError:
        return
    try:
        if int(stat_fields(pid)[3]) == session:
            signal.pidfd_send_signal(held, signal.SIGKILL)
    except (FileNotFoundError, ProcessLookupError):
        pass
    finally:
        os.close(held)


def stat_fields(pid):
    """The fields of `/proc/<pid>/stat` after the process's name: its state, parent, group and session first."""
    with open(f"/proc/{pid}/stat", "rb") as stat:
        return stat.read().rpartition(b")")[2].split()


def members(session):
    """The processes of `session` that have not ended, but its leader, by one pass over `/proc`."""
    found = []
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit() or int(entry.name) == session:
            continue
        try:
            fields = stat_fields(entry.name)
        # A process torn down while its entry is read: the entry is gone, or no process stands behind it.
        except (FileNotFoundError, ProcessLookupError):
            continue
        if int(fields[3]) == session and fields[0] != b"Z":
            found.append(int(entry.name))
    return found


def session_reachable():
    """Ends the import where `/proc` does not give a process's session or the system no descriptor of a process:
    the launcher reaches a stage's descendants by the one and signals each through the other, on Linux alone."""
    try:
        read = int(stat_fields("self")[3]) == os.getsid(0)
    except (OSError, IndexError, ValueError):
        read = False
    if not read:
        sys.exit("program_observation: /proc/self/stat gives no session of this process: a stage's descendants are "
                 "reached by their session, read from /proc, on Linux alone")
    try:
        os.close(os.pidfd_open(os.getpid()))
        held = hasattr(signal, "pidfd_send_signal")
    except (AttributeError, OSError):
        held = False
    if not held:
        sys.exit("program_observation: the system gives no descriptor of a process (os.pidfd_open and "
                 "signal.pidfd_send_signal: Linux 5.3, Python 3.9): a stage's descendant is signalled through one")


session_reachable()


def end_live():
    """Every live stage's session ended; each stage is reaped by its own thread, after this. A session that could
    not be emptied is said on stderr, once every other is ended: the runner is ending, by a signal or at its exit.
    Any other error of a session's sweep (the system refusing a reading of `/proc` or a descriptor of a process, a
    process that may not be signalled, a status line that does not read) is kept until every stage has had its
    kill, and the first one is raised then."""
    left, failed = [], None
    for proc in list(LIVE):
        try:
            kill_session(proc)
        except SessionLeft as session:
            left.append(f"{session}\n")
        except Exception as error:
            failed = failed or error
    if left:
        os.write(2, "".join(left).encode())
    if failed is not None:
        raise failed


PREVIOUS = {}


def ended(signum, frame):
    """The runner is ended: its stages' sessions first, then what the signal did before (its handler, or the end
    of the process by the signal). An error of the sweep is said on stderr and the signal ends the runner all the
    same: raised from here it would land in whatever the main thread is doing, where a handler of the system's
    errors takes it as its own operation's failure and the runner runs on."""
    try:
        end_live()
    except Exception as error:
        os.write(2, f"{type(error).__name__}: {error}\n".encode())
    previous = PREVIOUS[signum]
    if callable(previous):
        return previous(signum, frame)
    signal.signal(signum, signal.SIG_DFL)
    signal.raise_signal(signum)


def no_core():
    """Lowers the runner's own soft core limit to zero, once, for every stage to inherit: the soft limit is what the
    kernel reads for a core file and hands a capture program as the crashing process's limit (a listed compiler
    panic ends by SIGABRT, and a machine whose core pattern pipes to a capture program pays for every one). The hard
    limit is left as it is. The limit of this form: a stage that raises its own soft limit again is not held (no
    stage of the tables does)."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, resource.getrlimit(resource.RLIMIT_CORE)[1]))


def guard():
    """Installs `ended` for the signals that end a runner, where it can be installed and the signal is not
    ignored, and ends the live stages at the process's exit too; lowers the runner's soft core limit."""
    no_core()
    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            previous = signal.getsignal(signum)
            if previous not in (signal.SIG_IGN, None, ended):
                PREVIOUS[signum] = previous
                signal.signal(signum, ended)
    atexit.register(end_live)


guard()


# What every JVM a table starts is given. A JVM writes its own warnings to stdout, into a stream a table records,
# unless its logging goes to stderr; and the file of performance data it keeps under the temporary directory is
# locked against a JVM of the same id in another namespace over that directory, which is one such warning.
JVM_OPTIONS = ("-XX:-UsePerfData", "-Xlog:disable", "-Xlog:all=warning:stderr")
# How each tool takes them. The JDK's tools hand their JVM what follows -J. `scala-cli compile` hands its compiler's
# JVM what --javac-opt names behind -J: it refuses --java-opt, and of the options given as the compiler's own (-O)
# it hands on one -Xlog alone. The `java -version` it starts by itself takes no option of its command.
JVM_WORDS = {"java": JVM_OPTIONS,
             **dict.fromkeys(("javac", "javap", "jar"), tuple("-J" + option for option in JVM_OPTIONS)),
             "scala-cli": tuple(word for option in JVM_OPTIONS for word in ("--javac-opt", "-J" + option))}


def jvm(tool, *args):
    """The command of a JVM a table starts: the tool (its name, or a path that ends in it), its words of
    `JVM_WORDS`, the arguments. Scala CLI takes options behind its subcommand, so there the words follow the
    arguments (a command's sources follow the words)."""
    words = JVM_WORDS[os.path.basename(tool)]
    return [tool, *args, *words] if os.path.basename(tool) == "scala-cli" else [tool, *words, *args]


class Unflagged(SystemExit):
    """A JVM's command that `jvm` did not build: the runner's end, by the line `held` writes to stderr."""


# The audit events of a process's start, each with the place of the command among its arguments.
STARTS = {"subprocess.Popen": 1, "os.exec": 1, "os.posix_spawn": 1, "os.spawn": 2}


def held(event, arguments):
    """The audit hook over every process this one starts: a command whose program has the name of a tool of
    `JVM_WORDS` and whose words are not `jvm`'s ends the runner. What it does not see: a JVM started under another
    program's name (a shell's script, a stand-in that a plant puts on the path) and what a started tool starts."""
    at = STARTS.get(event)
    if at is None:
        return
    command = arguments[at]
    words = command.split() if isinstance(command, str) else [os.fsdecode(word) for word in command]
    name = os.path.basename(words[0]) if words else ""
    expected = JVM_WORDS.get(name)
    if expected is None:
        return
    given, span = tuple(words[1:]), len(expected)
    if (any(given[at:at + span] == expected for at in range(len(given) - span + 1)) if name == "scala-cli"
            else given[:span] == expected):
        return
    os.write(2, (f"program_observation: {name} started without {' '.join(expected)}: every JVM of a table is started "
                 f"by `jvm`'s command (the command: {' '.join(words)[:400]})\n").encode())
    raise Unflagged(1)


sys.addaudithook(held)


def run_stage(name, args, limit, roots, cwd=None, program=False):
    """One process as a stage, bounded as `bounded` bounds it. Beside it: both streams joined without colour, which
    is what the readers of a compiler's report take, and stderr as it was written. A program's stdout is its
    output, kept byte for byte; a tool's is recorded as its stderr is."""
    status, timed_out, stdout, stderr = bounded(args, limit, cwd)
    stdout, stderr = stdout.decode(), stderr.decode()
    return (dict(stage=name, exit=status, timed_out=timed_out, diagnostics=[],
                 stdout=stdout if program else recorded_stderr(stdout, roots, False),
                 stderr=recorded_stderr(stderr, roots, program)),
            COLOUR.sub("", stdout + "\n" + stderr), stderr)


def located(report, path, roots):
    """A build's diagnostics: scalac's from its report, this compiler's from its diagnostics file `path`."""
    entries = scalac_diagnostics(report) if path is None else teq_diagnostics(path)
    return [dict(severity=level, file=named(file, roots) if file else file, line=line, column=col,
                 message=[named(s, roots) for s in message])
            for level, file, line, col, message in entries]


def teq_diagnostics(path):
    return [(d["severity"], d.get("file"), d.get("line"), d.get("col"), d["message"].split("\n"))
            for d in read_teq_diagnostics(path, reader=parse) if d["severity"] != "outcome"]


def portable(stages, *directories):
    """A recorded stage names no directory of the machine it ran on: its digest is compared on another."""
    text = json.dumps(stages)
    for directory in directories:
        if str(directory) in text:
            raise ValueError(f"an observed stage names {directory}")
    return stages


def own(builds, runs, files, abnormal):
    """What the builds a program took part in hold of that ONE program, whose sources are `files`: how its build
    ended, the located diagnostics in its own sources in source order, and its runs. A shared build's streams and
    its unlocated diagnostics are no single program's; a build that ended abnormally is a build of one program,
    and its streams are that program's."""
    mine = {}
    for s in builds:
        for d in s["diagnostics"]:
            if d["file"] is not None and d["file"].rpartition("/")[2] in files:
                mine[json.dumps(d, sort_keys=True)] = d
    mine = sorted(mine.values(), key=lambda d: (d["file"], d["line"] or 0, d["column"] or 0, d["severity"], d["message"]))
    last = builds[-1]
    refused = not abnormal and any(d["severity"] == "error" for d in mine)
    build = dict(stage="build", exit=1 if refused else last["exit"], timed_out=last["timed_out"], diagnostics=mine,
                 stdout=last["stdout"] if abnormal else "", stderr=last["stderr"] if abnormal else "")
    return [build, *runs]


def verify_stages(stages):
    if not isinstance(stages, list) or [isinstance(s, dict) and s.get("stage") for s in stages] not in (
            ["build"], ["build", "program"]):
        raise ValueError("a program's stages are its build and, where it was run, its run")
    for stage in stages:
        exact_ids("stage", ("stage", "exit", "timed_out", "diagnostics", "stdout", "stderr"), stage)
        if (type(stage["exit"]) != int or type(stage["timed_out"]) != bool
                or not all(isinstance(stage[k], str) for k in ("stdout", "stderr"))
                or not isinstance(stage["diagnostics"], list)):
            raise ValueError("invalid observed stage")
        for diagnostic in stage["diagnostics"]:
            exact_ids("diagnostic", ("severity", "file", "line", "column", "message"), diagnostic)
            if (not isinstance(diagnostic["severity"], str) or not isinstance(diagnostic["file"], str)
                    or any(diagnostic[k] is not None and type(diagnostic[k]) != int for k in ("line", "column"))
                    or not isinstance(diagnostic["message"], list)
                    or not all(isinstance(line, str) for line in diagnostic["message"])):
                raise ValueError("invalid diagnostic")


def sha256(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
