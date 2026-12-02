#!/usr/bin/env python3
"""tests/support/inherited_signals.py <teq> | --self-test: what a program `teq interp` runs does with the signals it is
sent, against the JVM's answer for the same program (scalac 3.8.4's classes on `java`):
  blocked     SIGHUP, SIGINT and SIGTERM, each blocked by the parent before the exec, sent once the program
              (inherited_signals/Ready.scala, which waits for a line) says it runs: the JVM unblocks its shutdown
              signals at its start (HotSpot's signal_sets_init), so the program ends with 128 + n and prints nothing
              after its readiness line. teq keeps the mask its parent left and the program goes on: a departure,
              LISTED below with its reason, which a pass turns into a stale listing (a failure);
  pending     each blocked and pending at the exec of `teq compiler check` (inherited_signals/Empty.scala): the
              compiler finishes, exit 0 (teq's own behaviour as a compiler: no program runs);
  reading     nothing blocked, each sent while the program reads its stdin, held open: it ends with 128 + n;
  waiting     nothing blocked, each sent while the program sleeps (Sleep.scala), waits for a child (Child.scala, the
              child's pid on its readiness line, ended by the check) or accepts on a socket (Accept.scala): 128 + n;
  after-join  `teq interp`'s report after the program (TEQ_INTERP_CODE_STATS) blocked in a write to a full stderr,
              its process down to one thread: a SIGTERM (a second one 0.2 s after if the first was taken) ends it,
              143 by the interpreter's handler or by the signal (Linux, which shows the thread count and the wait).
Every check that sends a signal first reads the program's readiness line within READY_SECONDS (a named failure
otherwise), sends the signal, and only then reads the status; a status without its readiness line, or output after
it, fails. Each program runs in a process group of its own, killed at the check's end.
Prints one line per check that fails and a last line `inherited signals: <n> checks, <f> failed, <l> listed`; exits
1 when one fails. --self-test runs the checks against planted binaries: each plant fails the checks it must, its
control passes them."""
import os, queue, signal, stat, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent / "inherited_signals"
# The bounds. A real `teq compiler check` of Empty.scala takes 6 ms and a program's readiness line comes in 10-30 ms
# (master, a host at load 27-57); each bound is about a thousand times that. A binary that never answers meets each
# kind's bound TIMEOUTS_PER_KIND times, and the rest of that kind fail by name without waiting, so the units end in
# WORST_SECONDS at most, under run_interp.sh's 600 and qualify.sh's 900.
READY_SECONDS = float(os.environ.get("SIGNALS_READY_SECONDS", "20"))
STATUS_SECONDS = float(os.environ.get("SIGNALS_STATUS_SECONDS", "20"))
COMPILER_SECONDS = float(os.environ.get("SIGNALS_COMPILER_SECONDS", "20"))
AFTER_JOIN_SECONDS = float(os.environ.get("SIGNALS_AFTER_JOIN_SECONDS", "30"))
TIMEOUTS_PER_KIND = 2


def worst_seconds():
    return TIMEOUTS_PER_KIND * (READY_SECONDS + STATUS_SECONDS + COMPILER_SECONDS) + AFTER_JOIN_SECONDS
SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
# Departures from the JVM's answer that master already has, each with its reason; a listed check that passes fails.
LISTED = {f"interp with {s.name} blocked": "teq keeps the signal mask its parent left; the JVM unblocks its shutdown "
          "signals at its start (HotSpot's signal_sets_init)" for s in SIGNALS}


class Run:
    """The checks' verdicts, each line printed and flushed when it is made (a run cut by its caller's bound names what
    failed before the cut), and the timeouts met per kind of wait."""
    def __init__(self, quiet=False):
        self.checks, self.failed, self.listed, self.timeouts, self.quiet = 0, [], [], {}, quiet

    def say(self, line):
        if not self.quiet:
            print(line, flush=True)

    def check(self, name, ok, said, departure=False):
        """`departure`: what the check saw is the listed departure itself (for the blocked checks: the program
        survived the signal, printed `survived` and exited 0); a listed check failing otherwise fails."""
        self.checks += 1
        if name in LISTED:
            if ok:
                self.failed.append(f"{name}: passes, still listed ({LISTED[name]})")
                self.say(f"SIGNALS: {self.failed[-1]}")
            elif departure:
                self.listed.append(name)
                self.say(f"listed {name}: {LISTED[name]}")
            else:
                self.failed.append(f"{name}: {said}, not the listed departure")
                self.say(f"SIGNALS: {self.failed[-1]}")
        elif not ok:
            self.failed.append(f"{name}: {said}")
            self.say(f"SIGNALS: {self.failed[-1]}")

    def timed_out(self, kind):
        self.timeouts[kind] = self.timeouts.get(kind, 0) + 1

    def spent(self, *kinds):
        """The first of `kinds` whose waits have timed out TIMEOUTS_PER_KIND times, or None."""
        return next((k for k in kinds if self.timeouts.get(k, 0) >= TIMEOUTS_PER_KIND), None)

    def summary(self, why=""):
        return f"inherited signals: {self.checks} checks, {len(self.failed)} failed, {len(self.listed)} listed{why}"


# Every process group the units start, killed on their exit however it comes (`kill_all`).
STARTED = []
CURRENT = Run()


def kill_all():
    for p in STARTED:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def on_signal(sig, frame):
    kill_all()
    print(CURRENT.summary(f" (stopped by {signal.Signals(sig).name})"), flush=True)
    os._exit(128 + sig)


def start(args, preexec=None, **kw):
    def pre():
        os.setsid()
        if preexec:
            preexec()
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=pre, **kw)
    STARTED.append(p)
    return p


def kill_group(p):
    """Every process of the program's group (a child it left among them), whether or not the program has ended."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def stop(p):
    kill_group(p)
    if p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass


def read_line(p, seconds):
    """The program's first line within `seconds`, or None (the process group killed, so the reader returns)."""
    q = queue.Queue()
    threading.Thread(target=lambda: q.put(p.stdout.readline()), daemon=True).start()
    try:
        return q.get(timeout=seconds)
    except queue.Empty:
        stop(p)
        return None


def status(p, seconds):
    try:
        return p.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        stop(p)
        return f"none within {seconds:g} s"


def signalled(run, name, args, sig, ready_ok, preexec=None, stdin=subprocess.DEVNULL, release=False):
    """Starts the program, reads its readiness line, sends `sig`, then the status: 128 + n (or the signal) and nothing
    printed after. Where a kind of wait has timed out TIMEOUTS_PER_KIND times already, the check fails by name
    without starting."""
    spent = run.spent("readiness", "status")
    if spent:
        run.check(name, False, f"not run: {TIMEOUTS_PER_KIND} earlier waits for a {spent} timed out")
        return
    p = start(args, preexec=preexec, stdin=stdin)
    try:
        first = read_line(p, READY_SECONDS)
        if first is None:
            run.timed_out("readiness")
            run.check(name, False, f"no readiness line within {READY_SECONDS:g} s")
            return
        words = first.split()
        if not ready_ok(words):
            code = status(p, STATUS_SECONDS)
            run.check(name, False, f"no readiness line: printed {first!r}, exit {code}")
            return
        os.kill(p.pid, sig)
        if release:
            # A program that survives the signal (it waits for a line) is released after 0.5 s, so that it ends at
            # once and its survival is told, not waited for.
            try:
                p.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    p.stdin.write("go\n")
                    p.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
        code = status(p, STATUS_SECONDS)
        if isinstance(code, str):
            run.timed_out("status")
        # The group goes before its output is read: a child the program left holds the pipe open.
        kill_group(p)
        rest = p.stdout.read() if p.poll() is not None else ""
        run.check(name, code in (128 + sig, -sig) and rest.strip() == "",
                  f"exit {code}, printed after its readiness line {rest[:200]!r}",
                  departure=release and code == 0 and rest.split() == ["survived"])
    finally:
        stop(p)
        for f in (p.stdin, p.stdout):
            if f:
                try:
                    f.close()
                except BrokenPipeError:
                    pass


def ready(words):
    return words == ["ready"]


def ready_child(words):
    return len(words) == 2 and words[0] == "ready" and words[1].isdigit() and 1 < int(words[1]) <= 4194304


def run_checks(teq, after_join=True, run=None):
    run = run or Run()
    global CURRENT
    CURRENT = run
    for sig in SIGNALS:
        def block(sig=sig):
            signal.pthread_sigmask(signal.SIG_BLOCK, {sig})
        signalled(run, f"interp with {sig.name} blocked", [teq, "interp", str(HERE / "Ready.scala")], sig, ready,
                  preexec=block, stdin=subprocess.PIPE, release=True)

        name = f"compiler check with {sig.name} blocked and pending"
        if run.spent("compiler check"):
            run.check(name, False, f"not run: {TIMEOUTS_PER_KIND} earlier compiler checks timed out")
            continue

        def pend(sig=sig):
            signal.pthread_sigmask(signal.SIG_BLOCK, {sig})
            os.kill(os.getpid(), sig)
        p = start([teq, "compiler", "check", str(HERE / "Empty.scala")], preexec=pend, stdin=subprocess.DEVNULL)
        code = status(p, COMPILER_SECONDS)
        if isinstance(code, str):
            run.timed_out("compiler check")
        out = p.stdout.read() if p.poll() is not None else ""
        stop(p)
        p.stdout.close()
        run.check(name, code == 0, f"exit {code}, {out[:200]!r}")

    for sig in SIGNALS:
        signalled(run, f"interp reading its stdin, {sig.name} sent", [teq, "interp", str(HERE / "Ready.scala")], sig,
                  ready, stdin=subprocess.PIPE)

    for program, ok in (("Sleep", ready), ("Child", ready_child), ("Accept", ready)):
        for sig in SIGNALS:
            signalled(run, f"interp in {program}, {sig.name} sent", [teq, "interp", str(HERE / f"{program}.scala")], sig, ok)

    if after_join and sys.platform.startswith("linux"):
        r, w = os.pipe()
        os.set_blocking(w, False)
        try:
            while True:
                os.write(w, b"x" * 4096)
        except BlockingIOError:
            pass
        os.set_blocking(w, True)
        p = subprocess.Popen([teq, "interp", str(HERE / "Empty.scala")], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=w, env=dict(os.environ, TEQ_INTERP_CODE_STATS="1"),
                             start_new_session=True)
        STARTED.append(p)
        os.close(w)
        proc = Path(f"/proc/{p.pid}")
        try:
            deadline, reached = time.monotonic() + AFTER_JOIN_SECONDS, False
            while p.poll() is None and time.monotonic() < deadline and not reached:
                try:
                    reached = len(list((proc / "task").iterdir())) == 1 and "pipe_write" in (proc / "wchan").read_text()
                except OSError:
                    pass
                if not reached:
                    time.sleep(0.02)
            if reached:
                for _ in range(2):
                    if p.poll() is None:
                        os.kill(p.pid, signal.SIGTERM)
                        try:
                            p.wait(timeout=0.2)
                        except subprocess.TimeoutExpired:
                            pass
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
                run.check("SIGTERM after the join, one thread blocked in a write",
                          p.returncode in (-signal.SIGTERM, 128 + signal.SIGTERM), f"exit {p.poll()} after two SIGTERMs")
            else:
                run.check("SIGTERM after the join, one thread blocked in a write", False,
                          f"never one thread blocked in a write (exit {p.poll()})")
        finally:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait(timeout=10)
            os.close(r)
    return run


def expected_checks():
    return 18 + (1 if sys.platform.startswith("linux") else 0)


PLANTS = {
    # The JVM's answer to every check that sends a signal: the program says it is ready (a child's pid for Child), the
    # shutdown signals unblocked as the JVM's start does, then waits; `compiler check` exits 0.
    "jvm-like": r'''
import os, signal, subprocess, sys, time
if sys.argv[1] == "compiler": sys.exit(0)
signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM})
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM): signal.signal(s, signal.SIG_DFL)
if sys.argv[2].endswith("Child.scala"):
    c = subprocess.Popen(["sleep", "60"]); print("ready", c.pid, flush=True)
else:
    print("ready", flush=True)
time.sleep(60)
''',
    # A status without readiness: each run exits at once with 128 + SIGTERM, as a signalled program would.
    "early-status": "import sys\nsys.exit(0 if sys.argv[1] == 'compiler' else 143)\n",
    # teq's departure, exactly: the program keeps the mask its parent left, so a blocked signal waits and the released
    # program prints `survived` and exits 0; an unblocked one ends it.
    "keeps-mask": r'''
import signal, subprocess, sys, time
if sys.argv[1] == "compiler": sys.exit(0)
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM): signal.signal(s, signal.SIG_DFL)
if sys.argv[2].endswith("Child.scala"):
    c = subprocess.Popen(["sleep", "60"]); print("ready", c.pid, flush=True)
else:
    print("ready", flush=True)
if sys.argv[2].endswith("Ready.scala"):
    sys.stdin.readline(); print("survived", flush=True); sys.exit(0)
time.sleep(60)
''',
    # The reviewer's binary: silent on every invocation, `compiler check` too, each recording its pid.
    "silent": "import os, time\nd = os.environ.get('PLANT_PIDS')\nif d: open(os.path.join(d, str(os.getpid())), 'w').close()\ntime.sleep(1000)\n",
    # Readiness, then the signal ignored and a line printed: the status comes from elsewhere.
    "talks-after": r'''
import signal, sys, time
if sys.argv[1] == "compiler": sys.exit(0)
signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM})
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM): signal.signal(s, lambda *a: (print("survived", flush=True), sys.exit(143)))
print("ready 7" if sys.argv[2].endswith("Child.scala") else "ready", flush=True)
time.sleep(60)
''',
}


def alive(pid):
    """Whether `pid` is a live process (a zombie counts as gone)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False


def self_test():
    """The plants at scaled bounds, the waits' sum asserted under the callers' bounds."""
    global READY_SECONDS, STATUS_SECONDS, COMPILER_SECONDS
    real_worst = worst_seconds()
    READY_SECONDS, STATUS_SECONDS, COMPILER_SECONDS = 2.0, 2.0, 2.0
    bad = []
    if real_worst > 600 - 60:
        bad.append(f"the waits' sum at the real bounds, {real_worst:g} s, is not under run_interp.sh's 600 with a minute's margin")
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as t:
        results, seconds = {}, {}
        for name, body in PLANTS.items():
            f = Path(t) / name
            f.write_text(f"#!{sys.executable}\n" + body)
            f.chmod(f.stat().st_mode | stat.S_IEXEC)
            began = time.monotonic()
            # The after-join check reads /proc of a real interpreter; the plants model the programs' signals alone.
            results[name] = run_checks(str(f), after_join=False, run=Run(quiet=True))
            seconds[name] = time.monotonic() - began
        kill_all()
        signal_checks = 3 + 3 + 9  # blocked, reading, waiting
        ok = results["jvm-like"]
        # The control: the JVM's answer passes every check that sends a signal; the blocked checks pass, so they
        # read as stale listings (the listing names teq's departure, which the plant does not have).
        if [f for f in ok.failed if "still listed" not in f] or len(ok.failed) != 3:
            bad.append(f"jvm-like: {ok.failed}")
        for name in ("early-status", "talks-after"):
            r = results[name]
            sent = [f for f in r.failed + [f"{x}: listed" for x in r.listed] if "compiler check" not in f]
            if len(sent) != signal_checks:
                bad.append(f"{name}: {len(sent)} of {signal_checks} signal checks failed or listed: {r.failed[:3]}")
        r = results["silent"]
        if len(r.failed) != 18 or r.listed:
            bad.append(f"silent: {len(r.failed)} of 18 checks failed, {len(r.listed)} listed (none may be: its failures are not the departure)")
        k = results["keeps-mask"]
        if k.failed or len(k.listed) != 3:
            bad.append(f"keeps-mask: {k.failed[:3]}, {len(k.listed)} listed (the departure is the three listed checks alone)")
        for name in ("early-status", "talks-after"):
            if results[name].listed:
                bad.append(f"{name}: {len(results[name].listed)} listed (its failures are not the departure)")
        if seconds["silent"] > worst_seconds() - AFTER_JOIN_SECONDS + 5:
            bad.append(f"silent: {seconds['silent']:.1f} s, over the scaled waits' sum {worst_seconds() - AFTER_JOIN_SECONDS:g} s")
        # SIGTERM to the units on the silent binary: the summary printed, every program's group killed.
        pids = Path(t) / "pids"
        pids.mkdir()
        env = dict(os.environ, PLANT_PIDS=str(pids), SIGNALS_READY_SECONDS="30", SIGNALS_COMPILER_SECONDS="30")
        u = subprocess.Popen([sys.executable, "-B", __file__, str(Path(t) / "silent")], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, env=env)
        deadline = time.monotonic() + 20
        while not any(pids.iterdir()) and time.monotonic() < deadline:
            time.sleep(0.1)
        time.sleep(0.5)
        u.send_signal(signal.SIGTERM)
        try:
            out, _ = u.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            u.kill()
            out, _ = u.communicate()
            bad.append("SIGTERM: the units did not exit within 15 s")
        recorded = [int(x.name) for x in pids.iterdir()]
        time.sleep(1)
        left = [pid for pid in recorded if alive(pid)]
        for pid in left:
            os.kill(pid, signal.SIGKILL)
        if not recorded:
            bad.append("SIGTERM: the silent binary never started")
        if left:
            bad.append(f"SIGTERM: {len(left)} of {len(recorded)} programs left running")
        if not out.strip().splitlines() or "(stopped by SIGTERM)" not in out.strip().splitlines()[-1]:
            bad.append(f"SIGTERM: no summary line: {out.strip().splitlines()[-1:]!r}")
        # The control: the same run left alone (the scaled bounds) ends by itself, its summary printed, nothing left.
        pids2 = Path(t) / "pids2"
        pids2.mkdir()
        env2 = dict(os.environ, PLANT_PIDS=str(pids2), SIGNALS_READY_SECONDS="2", SIGNALS_STATUS_SECONDS="2",
                    SIGNALS_COMPILER_SECONDS="2", SIGNALS_AFTER_JOIN_SECONDS="2")
        bound = TIMEOUTS_PER_KIND * 6 + 2 + 30
        try:
            c = subprocess.run([sys.executable, "-B", __file__, str(Path(t) / "silent")], capture_output=True, text=True,
                               env=env2, timeout=bound)
            last = c.stdout.strip().splitlines()[-1:] or [""]
            if c.returncode != 1 or not last[0].startswith("inherited signals: ") or "stopped" in last[0]:
                bad.append(f"left alone: exit {c.returncode}, last line {last!r}")
        except subprocess.TimeoutExpired:
            bad.append(f"left alone: did not end within {bound} s")
        time.sleep(1)
        left2 = [int(x.name) for x in pids2.iterdir() if alive(int(x.name))]
        for pid in left2:
            os.kill(pid, signal.SIGKILL)
        if left2:
            bad.append(f"left alone: {len(left2)} programs left running")
        print(f"inherited signals self-test: {len(PLANTS)} plants and a SIGTERM, "
              f"{'all as expected' if not bad else bad}; silent {seconds['silent']:.1f} s; the waits' sum at the real bounds {real_worst:g} s", flush=True)
    return not bad


def main():
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(0 if self_test() else 1)
    run = run_checks(sys.argv[1])
    kill_all()
    if run.checks != expected_checks():
        run.failed.append(f"{run.checks} checks run, {expected_checks()} expected on {sys.platform}")
        print(f"SIGNALS: {run.failed[-1]}", flush=True)
    print(run.summary(), flush=True)
    sys.exit(1 if run.failed else 0)


if __name__ == "__main__":
    main()
