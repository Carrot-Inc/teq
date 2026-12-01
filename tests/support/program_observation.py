"""What a compiler and a JVM did for one program of a batch: the stages a table binds a listed line to."""
import atexit
import hashlib
import json
import os
import signal
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
from dotty import COLOUR, read_teq_diagnostics
from harness import scalac_diagnostics
from matrix_records import exact_ids, parse
from recorded_stderr import recorded_stderr


def named(text, roots):
    """`roots` gives each directory its token, as in `{"$WORK": work}`; a directory inside another comes first."""
    for token, root in roots.items():
        text = text.replace(str(root) + "/", token + "/")
    return text


# Seconds a stage's streams are read once its process group has been killed at its bound: what the pipes still
# hold is read at once, and a descendant that left the group may hold them open for as long as it lives.
DRAIN = 0.5
# The processes of the stages running now. Each leads a group of its own, which an outer bound on the runner (a
# signal to the runner's group) does not reach: the runner ends them as it is ended.
LIVE = set()


def bounded(args, limit, cwd=None):
    """The tables' one launcher: one process in a process group of its own, its streams read until both end or
    `limit` seconds pass. At the bound the group is killed and the process reaped; the result is the exit, whether
    the bound fell, and the streams as far as they were read."""
    with subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as proc:
        LIVE.add(proc)
        try:
            stdout, stderr = proc.communicate(timeout=limit)
            return proc.returncode, False, stdout, stderr
        except subprocess.TimeoutExpired:
            end_group(proc)
            try:
                stdout, stderr = proc.communicate(timeout=DRAIN)
            except subprocess.TimeoutExpired as held:
                stdout, stderr = held.stdout or b"", held.stderr or b""
            return proc.returncode, True, stdout, stderr
        except BaseException:
            end_group(proc)
            raise
        finally:
            LIVE.discard(proc)


def end_group(proc):
    kill_group(proc)
    proc.wait()


def kill_group(proc):
    # Until the process is reaped its id names its group and no other.
    if proc.returncode is None:
        os.killpg(proc.pid, signal.SIGKILL)


def end_live():
    for proc in list(LIVE):
        kill_group(proc)


PREVIOUS = {}


def ended(signum, frame):
    """The runner is ended: its stages' groups first, then what the signal did before (its handler, or the end of
    the process by the signal)."""
    end_live()
    previous = PREVIOUS[signum]
    if callable(previous):
        return previous(signum, frame)
    signal.signal(signum, signal.SIG_DFL)
    signal.raise_signal(signum)


def guard():
    """Installs `ended` for the signals that end a runner, where it can be installed and the signal is not
    ignored, and ends the live stages at the process's exit too."""
    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            previous = signal.getsignal(signum)
            if previous not in (signal.SIG_IGN, None, ended):
                PREVIOUS[signum] = previous
                signal.signal(signum, ended)
    atexit.register(end_live)


guard()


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
    if path is None:
        entries = scalac_diagnostics(report)
    else:
        entries = ((d["severity"], d.get("file"), d.get("line"), d.get("col"), d["message"].split("\n"))
                   for d in read_teq_diagnostics(path, reader=parse) if d["severity"] != "outcome")
    return [dict(severity=level, file=named(file, roots) if file else file, line=line, column=col,
                 message=[named(s, roots) for s in message])
            for level, file, line, col, message in entries]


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
