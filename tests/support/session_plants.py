"""The plants of a stage's session (tests/support/program_observation.py): a descendant of a stage that makes a process
group of its own, or GNU `timeout` (which does so itself) as the stage's child, is ended with the stage at its bound
and with a runner that is ended; one that leaves the session by `setsid` is not, the launcher's stated limit; a
stage that ends by itself costs no read of `/proc`. A session that is not empty after its kill is an error naming
what is left, at a stage's bound, and a line on stderr once the other stages are ended, at a runner's end; a member's
id that names a process of another session is not signalled. Where `/proc` gives no session, or the system no
descriptor of a process, the launcher's import ends by name. Each leaving descendant ignores SIGTERM, so that only
the session's kill reaches it."""
import builtins
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from unittest.mock import patch

import program_observation

OWN_GROUP = "stage's descendant in a group of its own"
RUNNER_ENDED = "ended runner's stage's descendant in a group of its own"
TIMEOUT_CHILD = "timeout as a stage's child"
LEFT_SESSION = "descendant that left the session: the limit"
ALONE = "stage ending alone reads no /proc"
NO_SESSION = "import where /proc gives no session"
NOT_EMPTIED = "session not empty after its kill: named at the bound"
OTHER_SESSION = "member's id naming another session's process: not signalled"
RUNNER_NOT_EMPTIED = "session not empty at a runner's end: the others ended, then said"
NO_DESCRIPTOR = "import where the system gives no process descriptor"
SWEEP_FAILING = "session's sweep failing at a runner's end: every stage ended, the error said, the signal obeyed"
KINDS = (OWN_GROUP, RUNNER_ENDED, TIMEOUT_CHILD, LEFT_SESSION, ALONE, NO_SESSION, NOT_EMPTIED, OTHER_SESSION,
         RUNNER_NOT_EMPTIED, NO_DESCRIPTOR, SWEEP_FAILING)

# A descendant that leaves its stage's group (`setpgid`) or session (`setsid`), writes its process id and sleeps.
LEAVER = r'''import os, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
os.setsid() if sys.argv[1] == "setsid" else os.setpgid(0, 0)
open(sys.argv[2] + ".part", "w").write(str(os.getpid()))
os.replace(sys.argv[2] + ".part", sys.argv[2])
time.sleep(60)
'''
# A stage that writes its session, starts the leaver, waits until it has left, and sleeps past its bound.
STAGE = r'''import os, subprocess, sys, time
open(sys.argv[3], "w").write(str(os.getsid(0)))
subprocess.Popen([sys.executable, "-c", sys.argv[1], sys.argv[2], sys.argv[4]])
deadline = time.monotonic() + 60
while not os.path.exists(sys.argv[4]) and time.monotonic() < deadline:
    time.sleep(0.01)
time.sleep(60)
'''
# A runner of stages: it loads the launcher, whose guard ends the live stages when the runner is ended, and starts
# one stage whose leaver makes a group of its own.
RUNNER = r'''import sys
sys.path[:0] = [sys.argv[1]]
import program_observation
stage, leaver, session, pid = sys.argv[2:6]
program_observation.bounded([sys.executable, "-c", stage, leaver, "setpgid", session, pid], 60)
'''
# A process that cannot read `/proc` and loads the launcher.
NO_PROC = r'''import builtins, sys
real = builtins.open
def no_proc(path, *args, **kwargs):
    if str(path).startswith("/proc"):
        raise FileNotFoundError(path)
    return real(path, *args, **kwargs)
builtins.open = no_proc
sys.path[:0] = [sys.argv[1]]
import program_observation
'''
# A process that has no descriptor of a process and loads the launcher.
NO_HELD = r'''import os, sys
del os.pidfd_open
sys.path[:0] = [sys.argv[1]]
import program_observation
'''
# A runner at its end with two live stages, the first of a session whose reading never comes back empty (it gives a
# process of another session, the plant's own): it prints that process's id, how each stage ended, and how that
# process did within the seconds it is given (None: it lives).
ENDING = r'''import subprocess, sys
sys.path[:0] = [sys.argv[1]]
import program_observation
other, first, second = (subprocess.Popen(["sleep", "60"], start_new_session=True) for _ in range(3))
try:
    real = program_observation.members
    program_observation.members = lambda session: [other.pid] if session == first.pid else real(session)
    program_observation.SWEEP_SECONDS = float(sys.argv[2])
    program_observation.LIVE = (first, second)
    program_observation.end_live()
    ends = [first.wait(timeout=5), second.wait(timeout=5)]
    try:
        ends.append(other.wait(timeout=float(sys.argv[3])))
    except subprocess.TimeoutExpired:
        ends.append(None)
    print(other.pid, *ends)
finally:
    for proc in (other, first, second):
        proc.kill()
        proc.wait()
'''
# A runner with two live stages that is ended by SIGTERM, with its descriptors to spare or (`exhausted`, `handling`)
# with every one taken, so that no reading of `/proc` can start: it writes its stages' ids first. `handling`: the
# signal comes while the main thread is inside an operation whose failure by the system's error it handles, as the
# tables' runners do; a runner that takes the sweep's error for that failure runs on and ends 7.
FAILING = r'''import os, resource, signal, sys, threading, time
from pathlib import Path
sys.path[:0] = [sys.argv[1]]
import program_observation
for _ in range(2):
    threading.Thread(target=program_observation.bounded, args=(["sleep", "infinity"], 3600)).start()
deadline = time.monotonic() + float(sys.argv[3])
while len(program_observation.LIVE) != 2 and time.monotonic() < deadline:
    time.sleep(0.01)
Path(sys.argv[2]).write_text(" ".join(str(proc.pid) for proc in program_observation.LIVE))
if sys.argv[4] != "spare":
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
    taken = []
    try:
        while True:
            taken.append(os.open("/dev/null", os.O_RDONLY))
    except OSError:
        pass
if sys.argv[4] == "handling":
    threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
    try:
        time.sleep(float(sys.argv[3]))
    except OSError:
        pass
    os._exit(7)
signal.raise_signal(signal.SIGTERM)
'''
# Seconds a planted stage has before its bound falls, a planted process to start, and a process ended by the launcher
# to be gone after it (a process that must not be ended is seen to live for as long).
BOUND = 1
STARTED = 20
GONE = 1
# Seconds a plant gives a session to be empty after its kill.
SWEPT = 0.3


def session_left(session):
    """The processes of `session` that have not ended, by `/proc`: the plant's own reading, apart from the
    launcher's."""
    left = []
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                fields = Path(f"/proc/{name}/stat").read_bytes().rpartition(b")")[2].split()
            except (FileNotFoundError, ProcessLookupError):
                continue
            if int(fields[3]) == session and fields[0] != b"Z":
                left.append(int(name))
    return left


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_bytes().rpartition(b")")[2].split()[0] != b"Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


def end(pids):
    """A plant ends what it started that outlived the launcher, by process id."""
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def read_id(path, what):
    if not path.exists():
        raise RuntimeError(f"session plant: {what} had not started")
    return int(path.read_text())


def none_left(kind, session, what):
    """No process of `session` is left within GONE seconds; else a ValueError naming each that is (each then ended
    by the plant)."""
    deadline = time.monotonic() + GONE
    while True:
        left = sorted(session_left(session))
        if not left:
            return
        if time.monotonic() > deadline:
            end(left)
            raise ValueError(f"session plant ({kind}): the processes {', '.join(map(str, left))} of the stage's "
                             f"session outlived {what}")
        time.sleep(0.05)


def staged(work, kind, how):
    """A stage whose leaver leaves by `how`, at its bound: its session and the leaver's id."""
    work.mkdir(parents=True)
    session, pid = work / "session", work / "leaver"
    status, timed_out, _, _ = program_observation.bounded(
        [sys.executable, "-c", STAGE, LEAVER, how, str(session), str(pid)], BOUND)
    if not timed_out:
        raise RuntimeError(f"session plant ({kind}): the stage ended before its bound (exit {status})")
    return read_id(session, "the stage"), read_id(pid, "the leaver")


def own_group(work):
    """A stage's descendant in a group of its own: no process of the stage's session is left after its bound."""
    session, _ = staged(work, OWN_GROUP, "setpgid")
    none_left(OWN_GROUP, session, "its bound")
    return f"gone within {GONE} s of its stage's bound"


def runner_ended(work):
    """A runner that is ended (SIGTERM) while its stage runs: the stage's descendant in a group of its own is gone
    with it, by the runner's guard."""
    work.mkdir(parents=True)
    session, pid = work / "session", work / "leaver"
    support = str(Path(program_observation.__file__).resolve().parent)
    runner = subprocess.Popen([sys.executable, "-c", RUNNER, support, STAGE, LEAVER, str(session), str(pid)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
    try:
        deadline = time.monotonic() + STARTED
        while not pid.exists() and runner.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        if not pid.exists():
            raise RuntimeError(f"session plant ({RUNNER_ENDED}): the runner's stage had not started its descendant: "
                               f"{runner.stderr.read().decode()[-1000:] if runner.poll() is not None else 'running'}")
        stage, leaver = read_id(session, "the runner's stage"), read_id(pid, "the leaver")
        runner.terminate()
        try:
            status = runner.wait(timeout=STARTED)
        except subprocess.TimeoutExpired:
            end([leaver, *session_left(stage)])
            raise ValueError(f"session plant ({RUNNER_ENDED}): the runner was still running {STARTED} s after "
                             "SIGTERM") from None
        if status != -signal.SIGTERM:
            end([leaver, *session_left(stage)])
            raise ValueError(f"session plant ({RUNNER_ENDED}): the runner ended {status}, not by SIGTERM")
        none_left(RUNNER_ENDED, stage, "its runner's end")
    finally:
        if runner.poll() is None:
            runner.kill()
            runner.wait()
        runner.stderr.close()
    return f"gone within {GONE} s of its runner's end by SIGTERM"


def timeout_child(work):
    """GNU `timeout` as the stage's child, which puts itself in a group of its own, and the command it runs."""
    timeout = shutil.which("timeout")
    if not timeout:
        raise RuntimeError(f"session plant ({TIMEOUT_CHILD}): no timeout command")
    work.mkdir(parents=True)
    session = work / "session"
    status, timed_out, _, _ = program_observation.bounded(
        ["sh", "-c", f'echo $$ > "$1"; {timeout} 30 sleep 30; echo "$?"', "stage", str(session)], BOUND)
    if not timed_out:
        raise RuntimeError(f"session plant ({TIMEOUT_CHILD}): the stage ended before its bound (exit {status})")
    none_left(TIMEOUT_CHILD, read_id(session, "the stage"), "its bound")
    return f"timeout 30 sleep 30 is gone within {GONE} s of its stage's bound"


def left_session(work):
    """The launcher's limit: a descendant that leaves the stage's session by `setsid` outlives its bound."""
    _, pid = staged(work, LEFT_SESSION, "setsid")
    time.sleep(GONE)
    survived = alive(pid)
    end([pid])
    if not survived:
        raise ValueError(f"session plant ({LEFT_SESSION}): a descendant that left the stage's session by setsid was "
                         "ended: the stated limit no longer holds")
    return "a descendant that left the stage's session by setsid outlives the bound (ended by the plant)"


def alone(work):
    """A stage that ends by itself with no descendant reads nothing of `/proc` (the launcher's normal path)."""
    reads = []

    def counted(real):
        def call(path=".", *args, **kwargs):
            if isinstance(path, (str, bytes, os.PathLike)) and os.fsdecode(path).startswith("/proc"):
                reads.append(path)
            return real(path, *args, **kwargs)
        return call

    with patch.object(builtins, "open", counted(builtins.open)), patch.object(os, "scandir", counted(os.scandir)), \
            patch.object(os, "listdir", counted(os.listdir)):
        status, timed_out, stdout, _ = program_observation.bounded(["sh", "-c", "echo alone"], BOUND + STARTED)
    if (status, timed_out, stdout) != (0, False, b"alone\n"):
        raise RuntimeError(f"session plant ({ALONE}): the stage ended with exit {status}"
                           f"{', timed out' if timed_out else ''}")
    if reads:
        raise ValueError(f"session plant ({ALONE}): a stage that ended alone read /proc {len(reads)} times")
    return "a stage that ended alone read /proc 0 times"


def outsider():
    """A process of a session of its own, the plant's: what a member's id would name once the system gave it to
    another process."""
    return subprocess.Popen(["sleep", "60"], start_new_session=True)


def ended(procs):
    for proc in procs:
        proc.kill()
        proc.wait()


def not_emptied(work):
    """A session whose reading never comes back empty: `bounded` ends at the stage's bound by `SessionLeft` naming
    what is left, the stage reaped and no longer live."""
    other = outsider()
    try:
        with patch.object(program_observation, "members", lambda session: [other.pid]), \
                patch.object(program_observation, "SWEEP_SECONDS", SWEPT):
            try:
                program_observation.bounded(["sleep", "60"], BOUND)
            except program_observation.SessionLeft as left:
                said = str(left)
            else:
                raise ValueError(f"session plant ({NOT_EMPTIED}): a session not empty {SWEPT} s after its kill ended "
                                 "its stage without a word")
        if f" {other.pid} " not in said or program_observation.LIVE:
            raise ValueError(f"session plant ({NOT_EMPTIED}): the error does not name the process {other.pid}, or "
                             f"the stage is still live ({len(program_observation.LIVE)}): {said!r}")
    finally:
        ended([other])
    return said.replace(f" {other.pid} ", " <id> ")


def other_session(work):
    """A member's id that names a process of another session by the time it is signalled: that process lives."""
    other, stage = outsider(), outsider()
    try:
        with patch.object(program_observation, "members", lambda session: [other.pid]), \
                patch.object(program_observation, "SWEEP_SECONDS", SWEPT):
            try:
                program_observation.kill_session(stage)
            except program_observation.SessionLeft:
                pass
        try:
            status = other.wait(timeout=GONE)
        except subprocess.TimeoutExpired:
            return "a process of another session, its id given as a member's, was not signalled"
        raise ValueError(f"session plant ({OTHER_SESSION}): a process of another session, its id given as a "
                         f"member's, was ended ({status})")
    finally:
        ended([other, stage])


def runner_not_emptied(work):
    """A runner at its end with two live stages, the first's session never read empty: the second is ended all the
    same, and the first's left processes are said on stderr in one line."""
    support = str(Path(program_observation.__file__).resolve().parent)
    done = subprocess.run([sys.executable, "-c", ENDING, support, str(SWEPT), str(GONE)], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=STARTED)
    words = done.stdout.split()
    said = done.stderr.splitlines()
    killed = str(-signal.SIGKILL)
    if done.returncode or len(words) != 4 or words[1:] != [killed, killed, "None"] or len(said) != 1 or \
            not said[0].startswith(f"program_observation: the processes {words[0]} of a stage's session were left"):
        raise ValueError(f"session plant ({RUNNER_NOT_EMPTIED}): expected both stages ended by SIGKILL, the other "
                         f"session's process alive and one line naming it, got exit {done.returncode}, "
                         f"{done.stdout.strip()!r}, {done.stderr[-500:]!r}")
    return "both stages ended; " + said[0].replace(f" {words[0]} ", " <id> ")


def sweep_failing(work):
    """A runner ended while it has two live stages and no descriptor left, so that neither session can be read:
    each stage is ended all the same, the system's error is the last line said, and the runner ends by the signal,
    also where its main thread handles such an error of its own work; the control, the same runner with
    descriptors to spare, ends by the signal."""
    work.mkdir(parents=True)
    support = str(Path(program_observation.__file__).resolve().parent)
    for how in ("spare", "handling", "exhausted"):
        ids = work / how
        runner = subprocess.Popen([sys.executable, "-c", FAILING, support, str(ids), str(STARTED), how],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                  start_new_session=True)
        try:
            _, said = runner.communicate(timeout=STARTED)
        except subprocess.TimeoutExpired:
            runner.kill()
            _, said = runner.communicate()
        stages = [int(word) for word in ids.read_text().split()] if ids.exists() else []
        deadline = time.monotonic() + GONE
        while any(map(alive, stages)) and time.monotonic() < deadline:
            time.sleep(0.05)
        living = [pid for pid in stages if alive(pid)]
        end(living)
        last = said.decode(errors="replace").strip().splitlines()[-1:]
        named = how == "spare" or (bool(last) and last[0].startswith("OSError: [Errno 24] "))
        if len(stages) != 2 or runner.returncode != -signal.SIGTERM or living or not named:
            raise ValueError(f"session plant ({SWEEP_FAILING}): with descriptors {how}, expected two stages ended and "
                             f"the runner ending {-signal.SIGTERM}, got stages {len(stages)}, left alive "
                             f"{len(living)}, the runner ending {runner.returncode}: {last}")
    return ("each stage ended, the sweep's error said (OSError, errno 24), and the runner ended by SIGTERM, also "
            "inside its own handler of such an error; with descriptors to spare it ended by SIGTERM")


def import_ends(kind, script, expected):
    """The launcher's import in a process that lacks what it needs: ended by name in one line, no traceback."""
    support = str(Path(program_observation.__file__).resolve().parent)
    done = subprocess.run([sys.executable, "-c", script, support], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=STARTED)
    if done.returncode != 1 or not done.stderr.startswith(expected) or len(done.stderr.splitlines()) != 1:
        raise ValueError(f"session plant ({kind}): expected exit 1 and one line starting {expected!r}, got exit "
                         f"{done.returncode}: {done.stderr[-500:]!r}")
    return done.stderr.strip()


def no_session(work):
    return import_ends(NO_SESSION, NO_PROC, "program_observation: /proc/self/stat gives no session of this process: ")


def no_descriptor(work):
    return import_ends(NO_DESCRIPTOR, NO_HELD, "program_observation: the system gives no descriptor of a process ")


PLANTS = {OWN_GROUP: own_group, RUNNER_ENDED: runner_ended, TIMEOUT_CHILD: timeout_child, LEFT_SESSION: left_session,
          ALONE: alone, NO_SESSION: no_session, NOT_EMPTIED: not_emptied, OTHER_SESSION: other_session,
          RUNNER_NOT_EMPTIED: runner_not_emptied, NO_DESCRIPTOR: no_descriptor, SWEEP_FAILING: sweep_failing}


def plants(work):
    """Each plant in a directory of its own under `work`: its line, then its kind."""
    for number, (kind, plant) in enumerate(PLANTS.items()):
        print(f"plant {kind}: {plant(Path(work) / f'session-{number}')}")
        yield kind


if __name__ == "__main__":
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as scratch:
        print(f"session plants: {len(list(plants(scratch)))} of {len(KINDS)} kinds")
