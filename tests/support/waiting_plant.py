"""A process that leaves a descendant holding both its streams, and what a stage that runs it does: it reads "timed
out" within its bound and a second, and nothing it started is left."""
from contextlib import contextmanager
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time
from unittest.mock import patch

import program_observation

# Far past any bound a plant sets: a stage that waits for the descendant is seen to wait.
DESCENDANT = "sleep 20"
# Seconds a runner has to start its stage, and to end once it is signalled.
STARTUP = 120
OUTER = 5


def lingering(directory, name, real, only=None):
    """`directory/name` in the place of `real`: it starts the descendant, writes its process id to
    `directory/name.descendant`, then runs `real`. With `only`, an invocation that does not name `only` among its
    arguments is `real` alone."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    real = shlex.quote(str(real))
    alone = f'case " $* " in *" {only} "*) ;; *) exec {real} "$@";; esac\n' if only else ""
    pid = shlex.quote(str(directory / (name + ".descendant")))
    path.write_text(f'#!/bin/sh\n{alone}{DESCENDANT} &\necho $! > {pid}\n{real} "$@"\n')
    path.chmod(0o755)
    return str(path)


@contextmanager
def timed_stages():
    """While open: each stage's bound, whether it fell, and the stage's seconds by the wall."""
    seen = []
    real = program_observation.bounded

    def timed(args, limit, cwd=None):
        start = time.monotonic()
        result = real(args, limit, cwd)
        seen.append((limit, result[1], time.monotonic() - start))
        return result

    with patch.object(program_observation, "bounded", timed):
        yield seen


def proc_stat(pid):
    return Path(f"/proc/{pid}/stat").read_text()


def alive(pid, stat=proc_stat):
    """`stat`: the reader of a process's `/proc` status line (the plant's stand-in)."""
    if stat is not proc_stat or Path("/proc/self/stat").exists():
        try:
            return stat(pid).rpartition(")")[2].split()[0] != "Z"
        # A process torn down while its entry is read: the entry is gone (FileNotFoundError), or it still exists and
        # the read of its status finds no process behind it (ProcessLookupError).
        except (FileNotFoundError, ProcessLookupError):
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def waited(kind, seen, directory, name):
    """One stage reached its bound and ended within a second of it, and the descendant of `directory/name` is gone
    a second later at the most. Returns the stage's seconds."""
    fell = [(limit, seconds) for limit, timed_out, seconds in seen if timed_out]
    if len(fell) != 1:
        raise ValueError(f"{kind}: expected one stage at its bound, observed {len(fell)}")
    (limit, seconds), = fell
    if seconds > limit + 1:
        raise ValueError(f"{kind}: the stage took {seconds:.2f} s at a bound of {limit} s")
    gone(kind, int((directory / (name + ".descendant")).read_text()), "its stage")
    return seconds


def gone(kind, pid, what):
    deadline = time.monotonic() + 1
    while alive(pid):
        if time.monotonic() > deadline:
            raise ValueError(f"{kind}: the process {pid} outlived {what}")
        time.sleep(0.05)


def outer_bound(kind, directory, runner, signum=signal.SIGTERM):
    """`runner`, Python's source of a table's runner measuring one program, run under `timeout` (as the gate bounds a
    line) with a compiler that writes its process id and sleeps. Once the stage runs, `timeout` is sent `signum`,
    which it hands to the runner and to the runner's group as its bound would (and the runner is started with
    `signum` not ignored): the runner ends within a second and its stage is gone a second later at the most.
    Returns the runner's seconds from the signal to its end."""
    timeout = shutil.which("timeout")
    if not timeout:
        raise ValueError(f"{kind}: no timeout command")
    directory.mkdir(parents=True)
    pid = directory / "stage.pid"
    compiler = directory / "teq"
    compiler.write_text(f'#!/bin/sh\n[ "$1" = --version ] && {{ echo planted; exit 0; }}\n'
                        f'echo $$ > {shlex.quote(str(pid))}.part && mv {shlex.quote(str(pid))}.part '
                        f'{shlex.quote(str(pid))}\nexec {DESCENDANT}\n')
    compiler.chmod(0o755)
    with (directory / "runner.log").open("w") as log, subprocess.Popen(
            [timeout, "600", sys.executable, "-c", runner], cwd=directory, env=os.environ | {"TEQ": str(compiler)},
            stdout=log, stderr=log, preexec_fn=lambda: signal.signal(signum, signal.SIG_DFL)) as proc:
        deadline = time.monotonic() + STARTUP
        while not pid.exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                proc.terminate()
                raise ValueError(f"{kind}: the runner did not start its stage: {(directory / 'runner.log').read_text()}")
            time.sleep(0.05)
        start = time.monotonic()
        proc.send_signal(signum)
        try:
            proc.wait(timeout=OUTER)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise ValueError(f"{kind}: the runner was still running {OUTER} s after the signal")
        seconds = time.monotonic() - start
    if seconds > 1:
        raise ValueError(f"{kind}: the runner ended {seconds:.2f} s after the signal")
    gone(kind, int(pid.read_text()), "its runner")
    return seconds
