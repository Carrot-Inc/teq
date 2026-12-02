#!/usr/bin/env python3
"""Two teq binaries compared on one machine by balanced pairs: the gate's budget and runtime lines
on a remote machine (tests/gate.sh, docs/DEVELOPING.md "The timing lines on a machine").

  budget <master teq> <head teq> [options]
      the type phase of `teq compiler check --time` on every program of bench/programs.sh, the rows of
      bench/budgets.txt's type phase, every one present
  runtime <master teq> <head teq> [options]
      the quick size of bench/runtime.sh built by each binary (teq-dev under node, teq-jvm linked
      against scala-library and under java beside its jar, with bench/runtime.sh's flags), wall and steady-state time, the rows of
      bench/runtime-budgets.txt, every output checked against tests/cases; node and java are
      bench/runtime-machine.txt's, run by the paths it records whatever the PATH's order and checked
      first to be there with its versions; a program bench/runtime.sh's pairs_k names runs at the K given there
  api <master teq> <head teq> [options]
      the type phase of `teq compiler check --time` of an application's main modules, one row: the lists
      bench/app/app-lists.sh writes (APP_ROOT the checkout, APP_MODULES and APP_CLASSPATH files, APP_FLAGS the
      flags; bench/app/fixture-lists.scala writes them for the public corpus), every side with the same sources,
      class path and flags (`--werror` left out, as the products' build leaves it), `--std scala-library --target
      jvm --all-mains` and --threads N workers (default 8); each run has to complete with a type phase that is a
      positive number and the diagnostics (their first lines and count) the same as the first run's, of either side
  judge <runs.jsonl> [options]
      the verdicts of recorded runs again, under other settings
  advance <runs.jsonl>
      the line of bench/reference.txt that advances the reference to the head of a comparison of the
      sentinel's rows, the old reference as master: each row's ratio, the median of its cycles' means
  floors <runs.jsonl>...
      per class of rows (type; a runtime and a metric), the spread of the medians across every window of N
      cycles, the band rule's floor of the standard error
  calibrate <runs.jsonl>... [--tolerance pct] [--band k] [--limit x] [--trim n]
      for N of 3, 5 and 7 cycles, over every window of N consecutive cycles of runs of one binary
      against itself: the dispersion of the cycles' means and how often a row fails or is
      inconclusive
  --self-test
      the affinity's readings on planted topologies, the CPUs' records, the control and the aggregate on
      planted runs and a child launched under kept CPUs, no binary run (a cell of tests/gate-scripts.sh runs it)

The schedule: each program (a cell of the runtime line, one program on one runtime) starts with an
unmeasured run of each binary, then runs in cycles, a cycle being a master-head pair followed by a
head-master pair (the program's starting side first, the side alternating from one program to the
next); the cycles go round every program in turn, so that a burst of load meets one cycle of the
programs it falls on. Per row, each cycle gives the head's faster run over master's faster run, and
the row is judged on the median over the cycles and its band (see RULE); the cells with an
inconclusive row are measured once more, and a row inconclusive again leaves the line
inconclusive. Exit 0 within, 1 a row over or a run failed, 2 not run, 3
inconclusive.

Options: --out <dir> (default out/pairs/<line>), --cycles N, --tolerance <pct>, --ceilings <file>
(per-row ceilings over the reference, bench/reference.txt), --limit <x>, --programs <a,b,..>,
--start master|head, --reverse, --head-env NAME=VALUE (the head's runs and builds only),
--no-rerun, --label <name>, --unpinned (the runtime line on a machine bench/runtime-machine.txt
does not name, for runs by hand), --threads N (the api line's workers).

The budget line's own options:
  --affinity cores|given (default given): under `cores` every child (master's and the head's, warm-up and measured)
      starts on one thread of each core of the CPUs the process is given, the lowest of each group of siblings
      (affinity_of); the line sets no --threads and no TEQ_WORKERS, so teq's workers follow those CPUs. Where nothing
      can be changed (a topology file missing, unreadable or not parsing, every CPU a core of its own already, the
      call refused or not there) the line says why in its header and measures as given. The header prints the CPUs,
      cgroup's cpu.max and TEQ_WORKERS, every run's record carries the CPUs it ran on (a row whose runs mix two sets
      is refused, as two binaries would be), and the verdict line ends with the shape, `(cores: 4)` or `(as given: 8)`.
  --aggregate: the line judges one row, the sum over its cells of the head's faster run over master's per cycle, on
      the median of the cycles at a tolerance of 3 points (AGGREGATE_TOLERANCE); no rerun, no control.
A budget line against master (no --ceilings, no --aggregate) whose row ends over or inconclusive after its rerun runs
master against a byte copy of itself on those cells, the same shape, cycles and machine (out/control), and prints
under the row `control, master against a copy: <median> band <low>..<high>`; the row's verdict stays the head's.
"""
import datetime
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench"))
import runtime as harness  # noqa: E402

CYCLES = 7
TOLERANCE = {"budget": 10.0, "runtime": 15.0, "api": 10.0}
LIMIT = {"budget": 1.30, "runtime": 1.30, "api": 1.30}
# How a row's cycles are judged. "band": the median of the cycle means and its standard error, from their
# median absolute deviation in logarithms; over when the median less BAND standard errors exceeds the
# tolerance, within when the median plus them does not, inconclusive between. "range": inconclusive when the
# largest cycle mean over the smallest (TRIM of them left out at each end) exceeds the limit, else over when the
# median exceeds the tolerance.
RULE = "band"
CYCLE = "faster"
BAND = 2.0
TRIM = 0
# Under the band rule the standard error is at least the spread of the medians a row class showed across the
# windows of the calibration's sequences without pressure (bench/pairs.py floors), as a fraction in logarithms,
# so that seven cycles that happen to agree closely cannot fail a row the medians' own spread would not.
# From the sequences without pressure of 2026-10-01 on two remote machines (docs/DEVELOPING.md, "The timing
# lines on a machine"): type from A1, B1, A4, B4, the runtime classes from A1n, B1n, A4n, B4n.
FLOOR = {"type": 0.0096, "teq-dev steady": 0.0115, "teq-dev wall": 0.0130, "teq-jvm steady": 0.0179, "teq-jvm wall": 0.0174}


def floor_class(cell, metric):
    return f"{cell.split('.')[1]} {metric}" if "." in cell else metric
SIDES = ("master", "head")
CHECK_TIMEOUT = 60
API_TIMEOUT = 170
# A diagnostic's first line and the count after them, which the api line compares apart from the timings.
DIAGNOSTIC = re.compile(r"^\S.*:\d+:\d+: (error|warning|info)\b|^\d+ (errors?|warnings?) found")
BUILD_TIMEOUT = 300
RUN_TIMEOUT = 120
RUNTIMES = (("teq-dev", "node"), ("teq-jvm", "java"))


def fail_setup(message):
    print(message)
    sys.exit(2)


def parse_options(argv):
    opts = {"out": None, "cycles": None, "tolerance": None, "ceilings": None, "limit": None, "programs": None, "trim": None, "band": None,
            "start": "master", "reverse": False, "head_env": {}, "rerun": True, "label": None, "unpinned": False, "threads": 8,
            "affinity": "given", "aggregate": False}
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        value = argv[i + 1] if i + 1 < len(argv) else None
        if a in ("--out", "--cycles", "--tolerance", "--ceilings", "--limit", "--programs", "--start", "--head-env", "--label", "--trim", "--band", "--threads",
                 "--affinity"):
            if value is None:
                fail_setup(f"pairs: {a} takes a value")
            if a == "--head-env":
                name, _, val = value.partition("=")
                opts["head_env"][name] = val
            elif a in ("--cycles", "--trim", "--threads"):
                if not value.isdigit() or (a == "--threads" and int(value) < 1):
                    fail_setup(f"pairs: {a} takes a count, not {value}")
                opts[a[2:]] = int(value)
            elif a in ("--tolerance", "--limit", "--band"):
                opts[a[2:]] = float(value)
            elif a == "--programs":
                opts["programs"] = [p for p in value.replace(",", " ").split() if p]
            else:
                opts[a[2:]] = value
            i += 2
            continue
        if a == "--reverse":
            opts["reverse"] = True
        elif a == "--no-rerun":
            opts["rerun"] = False
        elif a == "--unpinned":
            opts["unpinned"] = True
        elif a == "--aggregate":
            opts["aggregate"] = True
        elif a.startswith("--"):
            fail_setup(f"pairs: no option {a}")
        else:
            rest.append(a)
        i += 1
    if opts["start"] not in SIDES:
        fail_setup("pairs: --start is master or head")
    if opts["affinity"] not in ("cores", "given"):
        fail_setup("pairs: --affinity is cores or given")
    return opts, rest


def machine_identity():
    cpu = ""
    try:
        cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "")
    except OSError:
        cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    cpuset = ""
    try:
        cpuset = open("/sys/fs/cgroup/cpuset.cpus.effective").read().strip()
    except OSError:
        pass
    return f"{platform.node()} {platform.machine()} {cpu} {os.cpu_count()} cores" + (f", cpuset {cpuset}" if cpuset else "")


def load1():
    """The one-minute load average, on a remote machine the host's, which every machine there shares."""
    try:
        return round(os.getloadavg()[0], 2)
    except OSError:
        return 0.0


def own_cpu():
    """The CPU this machine's own processes use, in percent of a thread, as pool.sh reads it."""
    out = subprocess.run(["ps", "-eo", "pcpu"], capture_output=True, text=True, timeout=30).stdout.split()[1:]
    return round(sum(float(x) for x in out if x.replace(".", "", 1).isdigit()))


def version_of(teq):
    out = subprocess.run([teq, "--version"], capture_output=True, text=True, timeout=30)
    return out.stdout.strip() or f"(no version: exit {out.returncode})"


# The budget line's CPUs (owner-shared PAGE of 1 Dec, section 2): under `--affinity given` the children run on the
# CPUs the process was given; under `--affinity cores` on one thread of each core of them, the lowest allowed CPU of
# each group of siblings, every child (master's and the head's, warm-up and measured) started under that set and
# pairs.py's own process left as it is. Where nothing can be changed the line says why and measures as given.
SYSFS_CPU = "/sys/devices/system/cpu"
CGROUP = "/sys/fs/cgroup"


def parse_cpu_list(text):
    """The CPUs of a list such as `0-3,16-19`; ValueError where it is not one."""
    cpus = set()
    for part in text.strip().split(","):
        low, dash, high = part.partition("-")
        if not low.isdigit() or (dash and not high.isdigit()):
            raise ValueError(text)
        first, last = int(low), int(high) if dash else int(low)
        if last < first:
            raise ValueError(text)
        cpus.update(range(first, last + 1))
    return cpus


def cpu_text(cpus):
    """A set of CPUs as a list of ranges, `0-3,16-19`."""
    spans = []
    for cpu in sorted(cpus):
        if spans and cpu == spans[-1][1] + 1:
            spans[-1][1] = cpu
        else:
            spans.append([cpu, cpu])
    return ",".join(f"{a}-{b}" if b > a else f"{a}" for a, b in spans)


def cpu_max(cgroup=CGROUP):
    """The cgroup's CPU quota in CPUs (None for none or unread) and its words for the header."""
    try:
        text = open(os.path.join(cgroup, "cpu.max")).read().strip()
    except OSError as e:
        return None, f"cpu.max unread ({e.strerror or e})"
    parts = text.split()
    if len(parts) != 2 or not parts[1].isdigit() or not (parts[0] == "max" or parts[0].isdigit()) or int(parts[1]) == 0:
        return None, f"cpu.max unread ('{text}')"
    if parts[0] == "max":
        return None, "cpu.max max"
    quota = int(parts[0]) / int(parts[1])
    return quota, f"cpu.max {parts[0]}/{parts[1]} ({quota:g} CPUs)"


def try_affinity(cpus):
    """Why a child cannot be started under these CPUs, or nothing: tried once on a child that does nothing."""
    try:
        subprocess.run(["true"], preexec_fn=lambda: os.sched_setaffinity(0, cpus), check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    return None


def child_cpus(pid):
    """The CPUs a child process runs on, by its own status (Cpus_allowed_list), as a list `0-3,16-19`; None where the
    system keeps no such record (no /proc)."""
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("Cpus_allowed_list:"):
                return cpu_text(parse_cpu_list(line.split(":", 1)[1]))
    except (OSError, ValueError):
        pass
    return None


def launch(cmd, kept, timeout, **kw):
    """A child started under the kept CPUs (as given where none are kept), and the CPUs it got, read from its own status
    before it is reaped: (its CompletedProcess, those CPUs or None); TimeoutExpired past the bound, the child killed."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         preexec_fn=(lambda: os.sched_setaffinity(0, kept)) if kept else None, **kw)
    got = child_cpus(p.pid)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err), got


def affinity_of(mode, allowed=None, sysfs=SYSFS_CPU, cgroup=CGROUP, setter=None, env=None):
    """(the CPUs every child starts under, None for as given; the header's words; the verdict line's shape; the CPUs
    the runs ran on, as each record carries them)."""
    env = os.environ if env is None else env
    workers = f"TEQ_WORKERS {env['TEQ_WORKERS']}" if env.get("TEQ_WORKERS") is not None else "TEQ_WORKERS unset"
    if allowed is None and hasattr(os, "sched_getaffinity"):
        allowed = set(os.sched_getaffinity(0))
    quota, quota_text = cpu_max(cgroup)
    count = len(allowed) if allowed else os.cpu_count()
    given = cpu_text(allowed) if allowed else "-"

    def as_given(why):
        return None, f"affinity as given ({why}), {quota_text}, {workers}", f"as given: {count}", given

    if mode == "given":
        return as_given(f"{count} CPUs" + (f": {given}" if allowed else ""))
    if allowed is None:
        return as_given("not settable here")
    if not allowed:
        return as_given("no CPUs allowed read")
    lowest = {}
    for cpu in sorted(allowed):
        path = os.path.join(sysfs, f"cpu{cpu}", "topology", "thread_siblings_list")
        try:
            text = open(path).read()
        except OSError as e:
            return as_given(f"cpu{cpu}: {e.strerror or e}")
        try:
            siblings = parse_cpu_list(text)
        except ValueError:
            siblings = set()
        if cpu not in siblings:
            return as_given(f"cpu{cpu}: siblings '{text.strip()}' do not parse")
        lowest.setdefault(frozenset(siblings & allowed), cpu)
    kept = set(lowest.values())
    if len(kept) == len(allowed):
        return None, f"affinity: one thread of each core already ({len(kept)}), {quota_text}, {workers}", f"cores: {len(kept)}", given
    why = (setter or try_affinity)(kept)
    if why:
        return as_given(f"not settable: {why}")
    if quota is not None and quota < len(kept):
        quota_text += f", below the {len(kept)} kept"
    return kept, f"affinity cores: {cpu_text(kept)} of {given} ({len(kept)} cores), {quota_text}, {workers}", f"cores: {len(kept)}", cpu_text(kept)


# Runs: one JSON object a line, {attempt, cycle, pair, side, cell, at, t, load, cpus, values} where cycle -1 is the
# warm-up, pair is 1 or 2 and cpus the CPUs the run was started under (affinity_of).

def schedule(cells, cycles, start, reverse):
    order = list(reversed(cells)) if reverse else list(cells)
    first = SIDES.index(start)
    for c in range(cycles):
        for i, cell in enumerate(order):
            s = SIDES[(first + i) % 2]
            o = SIDES[(first + i + 1) % 2]
            if c == 0:
                yield (-1, 0, s, cell)
                yield (-1, 0, o, cell)
            yield (c, 1, s, cell)
            yield (c, 1, o, cell)
            yield (c, 2, o, cell)
            yield (c, 2, s, cell)


def measure_attempt(attempt, cells, opts, run_one, runs_file, started):
    errors = []
    with open(runs_file, "a") as out:
        for cycle, pair, side, cell in schedule(cells, opts["cycles"], opts["start"], opts["reverse"]):
            at = round(time.monotonic() - started, 3)
            values, error = run_one(side, cell)
            if error:
                errors.append(f"{cell} {side}: {error}")
                return errors
            # the CPUs the child reported, where its line reads them (the budget line), else the line's own
            got = values.pop("_cpus", None) if "_cpus" in values else opts.get("cpus")
            if got is not None and opts.get("cpus") is not None and got != opts["cpus"]:
                errors.append(f"{cell} {side}: the child ran on CPUs {got}, not the line's {opts['cpus']}")
                return errors
            out.write(json.dumps({"attempt": attempt, "cycle": cycle, "pair": pair, "side": side, "cell": cell,
                                  "at": at, "t": round(time.time(), 3), "load": load1(), "cpus": got, "values": values}) + "\n")
    return errors


def cycle_means(runs, cell, metric, statistic=None):
    """Per complete cycle the head's time over master's: under CYCLE "pairs" the geometric mean of the two pairs'
    ratios, under "faster" each side's faster run of the cycle over the other's, since a neighbour's load only
    ever adds time to a run."""
    by = {}
    for r in runs:
        if r["cell"] == cell and r["cycle"] >= 0 and metric in r["values"]:
            by[(r["cycle"], r["pair"], r["side"])] = r["values"][metric]
    means = []
    for c in sorted({k[0] for k in by}):
        sides = {side: [by.get((c, pair, side)) for pair in (1, 2)] for side in SIDES}
        if None in sides["master"] + sides["head"]:
            continue
        if (statistic or CYCLE) == "faster":
            m, h = min(sides["master"]), min(sides["head"])
            means.append(h / m if m > 0 else (1.0 if h == 0 else math.inf))
        else:
            ratios = [h / m if m > 0 else (1.0 if h == 0 else math.inf) for m, h in zip(sides["master"], sides["head"])]
            means.append(math.sqrt(ratios[0] * ratios[1]))
    return means


def dispersion_of(means, trim=None):
    kept = sorted(means)
    t = TRIM if trim is None else trim
    if t and len(kept) > 2 * t:
        kept = kept[t:len(kept) - t]
    return kept[-1] / kept[0] if kept[0] > 0 else math.inf


def band_of(means):
    logs = [math.log(m) for m in means]
    med = statistics.median(logs)
    mad = statistics.median(abs(x - med) for x in logs)
    return math.exp(med), 1.253 * 1.4826 * mad / math.sqrt(len(logs))


def verdict(means, tolerance, limit, rule=None, band=None, floor=0.0):
    """(verdict, the median, the spread: the standard error under the band rule, the dispersion under the range rule)"""
    if not means:
        return "missing", None, None
    if (rule or RULE) == "band":
        k = band or BAND
        med, se = band_of(means)
        se = max(se, floor)
        t = math.log(1 + tolerance / 100)
        if math.log(med) - k * se > t:
            return "over", med, se
        if math.log(med) + k * se <= t:
            return "within", med, se
        return "inconclusive", med, se
    med = statistics.median(means)
    dispersion = dispersion_of(means)
    if dispersion > limit:
        return "inconclusive", med, dispersion
    if (med - 1) * 100 > tolerance:
        return "over", med, dispersion
    return "within", med, dispersion


def rule_text(limit):
    return f"{BAND:g} standard errors" if RULE == "band" else f"dispersion limit {limit}" + (f", trimmed by {TRIM}" if TRIM else "")


def rows_of(runs):
    rows = []
    for r in runs:
        for metric in r["values"]:
            key = (r["cell"], metric)
            if key not in rows:
                rows.append(key)
    return rows


def cpu_sets(runs, cell):
    """The sets of CPUs a cell's runs carry (records before the CPUs were recorded carry none)."""
    return sorted({r["cpus"] for r in runs if r["cell"] == cell and r.get("cpus") is not None})


def judge_rows(runs, rows, tolerances, limit):
    """Per row (verdict, median, spread, means); a row whose runs ran on two sets of CPUs is refused (`mixed`, the
    sets in place of the spread), as two binaries would be."""
    judged = {}
    for cell, metric in rows:
        sets = cpu_sets(runs, cell)
        if len(sets) > 1:
            judged[(cell, metric)] = ("mixed", None, sets, [])
            continue
        means = cycle_means(runs, cell, metric)
        judged[(cell, metric)] = verdict(means, tolerances(cell, metric), limit, floor=FLOOR.get(floor_class(cell, metric), 0.0)) + (means,)
    return judged


def report_row(cell, metric, judged, tolerance, attempt):
    v, med, spread, means = judged
    mark = {"within": "ok", "over": "FAIL", "inconclusive": "INCONCLUSIVE", "missing": "FAIL", "mixed": "FAIL"}[v]
    if v == "missing":
        return f"{mark} {cell} {metric}: not measured"
    if v == "mixed":
        return f"{mark} {cell} {metric}: its runs ran on two sets of CPUs, {' and '.join(spread)}"
    cycles = " ".join(f"{(m - 1) * 100:+.1f}" for m in means)
    if RULE == "band":
        low, high = (med * math.exp(-BAND * spread) - 1) * 100, (med * math.exp(BAND * spread) - 1) * 100
        spread = f"band {low:+.1f} to {high:+.1f}% (standard error {spread * 100:.1f}%)"
    else:
        spread = f"dispersion {spread:.3f}"
    return (f"{mark} {cell} {metric}: {(med - 1) * 100:+.1f}% (tolerance {tolerance:.1f}%), {spread}, "
            f"attempt {attempt}, cycles {cycles}")


def read_ceilings(path):
    """Per row, the ratio over the reference a head may reach (bench/reference.txt): the ceiling of the
    last `reference` line, divided by each row's ratio at every `advance` since."""
    ceilings = {}
    for line in open(path):
        parts = line.split("#", 1)[0].split()
        if parts and parts[0] == "reference":
            ceilings = {"*": float(parts[parts.index("ceiling") + 1])}
        elif parts and parts[0] == "advance":
            for p in parts[3:]:
                row, ratio = p.split("=")
                ceilings[row] = ceilings.get(row, ceilings["*"]) / float(ratio)
    return ceilings


def reference_of(path):
    revision = None
    for line in open(path):
        parts = line.split("#", 1)[0].split()
        if parts and parts[0] in ("reference", "advance"):
            revision = parts[1]
    return revision


def program_list():
    script = ('work=out/budget; . bench/programs.sh > /dev/null || exit 1; '
              '[ -z "$left_out" ] || { printf "%s" "$left_out"; exit 3; }; '
              'for p in $programs; do printf "%s\\t%s\\n" "$p" "$(program_args "$p")"; done')
    out = subprocess.run(["bash", "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=600)
    if out.returncode == 3:
        fail_setup("pairs: the suite is not whole, programs left out for want of their jars:\n" + out.stdout)
    if out.returncode != 0:
        fail_setup("pairs: bench/programs.sh failed: " + (out.stderr or out.stdout)[-500:])
    return [tuple(l.split("\t", 1)) for l in out.stdout.splitlines() if l.strip()]


def frozen_rows(path, width):
    rows = []
    for line in open(path):
        parts = line.split()
        if line.startswith("#") or len(parts) != width:
            continue
        rows.append(tuple(parts[:-1]))
    return rows


def phases_of(text):
    out = subprocess.run(["bash", "-c", ". bench/phases.sh && phases"], cwd=ROOT, input=text, capture_output=True,
                         text=True, timeout=30)
    if out.returncode != 0:
        return None
    fields = out.stdout.split()
    values = dict(zip(fields[0::2], fields[1::2]))
    try:
        return {k: float(values[k]) for k in ("parse", "type", "total")}
    except (KeyError, ValueError):
        return None


_compiler_words = {}


def compiler_words(binary):
    """The words before the compiler's verb for a binary: `compiler` under the project verbs' spelling (`<binary>
    compiler --help` exits 0), none under the spelling before it (the usage, exit 2); probed once per path. Goes
    when bench/reference.txt advances past the first release carrying the project verbs at the top level."""
    if binary not in _compiler_words:
        probe = subprocess.run([binary, "compiler", "--help"], capture_output=True)
        _compiler_words[binary] = ["compiler"] if probe.returncode == 0 else []
    return _compiler_words[binary]


def side_env(side, opts, out_dir):
    env = dict(os.environ)
    env["TEQ_CACHE_DIR"] = os.path.join(out_dir, "cache", side)
    if side == "head":
        env.update(opts["head_env"])
    return env


def budget_line(teqs, opts):
    programs = dict(program_list())
    if opts["programs"]:
        rows = [(p, "type") for p in opts["programs"]]
    else:
        rows = [r for r in frozen_rows(os.path.join(ROOT, "bench/budgets.txt"), 3) if r[1] == "type"]
    missing = [p for p, _ in rows if p not in programs]
    unbudgeted = [] if opts["programs"] else [p for p in programs if (p, "type") not in rows]
    if missing or unbudgeted:
        fail_setup("pairs: the rows and the programs differ:" + "".join(f" {p} (no program)" for p in missing)
                   + "".join(f" {p} (no row in bench/budgets.txt)" for p in unbudgeted))
    cells = [p for p, _ in rows]

    def run_one(side, cell, binaries=None, out_dir=None):
        """One run of a side; `binaries` and `out_dir` in place of the line's for the control."""
        binary = (binaries or teqs)[side]
        cmd = [binary, *compiler_words(binary), "check"] + programs[cell].split() + ["--time"]
        try:
            p, got = launch(cmd, opts.get("kept"), CHECK_TIMEOUT, cwd=ROOT, env=side_env(side, opts, out_dir or opts["out"]))
        except subprocess.TimeoutExpired:
            return None, f"teq compiler check timed out after {CHECK_TIMEOUT} s"
        if p.returncode != 0:
            return None, f"teq compiler check exited {p.returncode}: {(p.stdout + p.stderr).strip()[-300:]}"
        values = phases_of(p.stdout + p.stderr)
        if values is None:
            return None, "no phases in the output of teq compiler check --time"
        return {"type": values["type"], "_cpus": got}, None

    return cells, [(c, "type") for c in cells], run_one


def api_line(teqs, opts):
    """The api line's one cell over the lists api-check.sh reads: refused (status 2) when one is unset or names what
    is not there."""
    missing = [k for k in ("APP_ROOT", "APP_MODULES", "APP_CLASSPATH") if not os.environ.get(k)]
    if missing or "APP_FLAGS" not in os.environ:
        fail_setup("pairs: the api line needs APP_ROOT, APP_MODULES, APP_CLASSPATH and APP_FLAGS (bench/app/app-lists.sh); unset: "
                   + " ".join(missing + ([] if "APP_FLAGS" in os.environ else ["APP_FLAGS"])))
    root = os.environ["APP_ROOT"]
    for k in ("APP_MODULES", "APP_CLASSPATH"):
        if not os.path.isfile(os.environ[k]):
            fail_setup(f"pairs: {k} names no file: {os.environ[k]}")
    sources = [w for l in open(os.environ["APP_MODULES"]) if not l.startswith("#") for w in l.split()]
    jars = [os.path.expanduser(l.strip()) for l in open(os.environ["APP_CLASSPATH"]) if l.strip() and not l.startswith("#")]
    absent = [w for w in sources if not os.path.exists(os.path.join(root, w))] + [j for j in jars if not os.path.exists(j)]
    if not sources or absent:
        fail_setup("pairs: the api line's inputs are not there: " + (" ".join(absent) if absent else "no sources in " + os.environ["APP_MODULES"]))
    flags = [f for f in os.environ["APP_FLAGS"].split() if f != "--werror"]
    args = sources + ["--classpath", ":".join(jars)] + flags + ["--std", "scala-library", "--target", "jvm", "--all-mains",
                                                               "--threads", str(opts["threads"]), "--time"]
    out_dir = opts["out"]
    seen = {}

    def run_one(side, cell):
        cmd = [teqs[side], *compiler_words(teqs[side]), "check"] + args
        try:
            p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=API_TIMEOUT, env=side_env(side, opts, out_dir))
        except subprocess.TimeoutExpired:
            return None, f"teq compiler check of the api timed out after {API_TIMEOUT} s"
        text = p.stdout + p.stderr
        if p.returncode != 0:
            return None, f"teq compiler check of the api exited {p.returncode}: {text.strip()[-300:]}"
        values = phases_of(text)
        if values is None or not math.isfinite(values["type"]) or values["type"] <= 0:
            return None, "no positive type phase in the output of teq compiler check --time"
        diagnostics = "\n".join(l for l in text.splitlines() if DIAGNOSTIC.match(l))
        first_side, first = seen.setdefault("first", (side, diagnostics))
        if diagnostics != first:
            return None, f"the diagnostics of a run of the {side}'s differ from the first run's, the {first_side}'s"
        return {"type": values["type"]}, None

    return ["app-api"], [("app-api", "type")], run_one


# Every JVM the runtime line starts runs without perf data and with its unified logging on stderr, so that no JVM
# warning reaches the stdout compared with tests/cases (the suites' seventh rule); never by JAVA_TOOL_OPTIONS.
JVM_FLAGS = ["-XX:-UsePerfData", "-Xlog:disable", "-Xlog:all=warning:stderr"]


def java_flags(text=None):
    """bench/runtime.sh's flags for teq-jvm's programs (or those of `text`, its planted line), after JVM_FLAGS."""
    if text is None:
        text = open(os.path.join(ROOT, "bench/runtime.sh")).read()
    m = re.search(r'^teq_java_flags="([^"]*)"$', text, re.M)
    if not m:
        fail_setup("pairs: no teq_java_flags line in bench/runtime.sh")
    return JVM_FLAGS + m.group(1).split()


def scala_library_jar():
    """bench/runtime.sh's pinned scala-library, which teq-jvm links against: in $COURSIER_CACHE or either
    conventional coursier cache, as bench/runtime.sh looks."""
    text = open(os.path.join(ROOT, "bench/runtime.sh")).read()
    m = re.search(r'^scala_version=(\S+)$', text, re.M)
    if not m:
        fail_setup("pairs: no scala_version line in bench/runtime.sh")
    version = m.group(1)
    home = os.path.expanduser("~")
    caches = ([os.environ["COURSIER_CACHE"]] if os.environ.get("COURSIER_CACHE") else []) + \
        [os.path.join(home, "Library/Caches/Coursier/v1"), os.path.join(home, ".cache/coursier/v1")]
    for cache in caches:
        jar = os.path.join(cache, f"https/repo1.maven.org/maven2/org/scala-lang/scala-library/{version}/scala-library-{version}.jar")
        if os.path.isfile(jar):
            return jar
    fail_setup(f"pairs: scala-library {version} is in no coursier cache ({', '.join(caches)})")


def quick_sizes():
    text = open(os.path.join(ROOT, "bench/runtime.sh")).read()
    block = re.search(r'^sizes="\n(.*?)^"$', text, re.M | re.S)
    if not block:
        fail_setup("pairs: no sizes table in bench/runtime.sh")
    sizes = {f[0]: (f[1], f[2]) for f in (l.split() for l in block.group(1).splitlines()) if len(f) == 5}
    overrides = re.search(r'^pairs_k="\n(.*?)^"$', text, re.M | re.S)
    if not overrides:
        fail_setup("pairs: no pairs_k table in bench/runtime.sh")
    for line in overrides.group(1).splitlines():
        if line.strip():
            program, k = line.split()
            if program not in sizes:
                fail_setup(f"pairs: {program} in pairs_k is missing from sizes in bench/runtime.sh")
            sizes[program] = (sizes[program][0], k)
    return sizes


def tool_identity(name, path=None):
    """`<name> <resolved path> <version>` of the tool at `path`, else of the one the PATH finds; None without one."""
    path = path or shutil.which(name)
    if not path or not os.access(path, os.X_OK):
        return None
    real = os.path.realpath(path)
    if name == "node":
        version = subprocess.run([real, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
    else:
        version = subprocess.run([real, "-version"], capture_output=True, text=True, timeout=30).stderr.splitlines()[0]
    return f"{name} {real} {version}"


def check_runtimes(opts, pinned=None):
    """The node and java the runtime line runs, their identities: the ones bench/runtime-machine.txt records, by
    their recorded paths, whatever the PATH leads to (a machine's PATH may lead to another node for other ends), each
    there with its recorded version; with --unpinned, else the PATH's."""
    pinned = pinned or os.path.join(ROOT, "bench/runtime-machine.txt")
    want = [l.strip() for l in open(pinned) if l.strip() and not l.startswith("#")] if os.path.exists(pinned) else []
    recorded = {l.split()[0]: l.split()[1] for l in want if len(l.split()) > 1}
    have = [tool_identity(name, recorded.get(name)) for name in ("node", "java")]
    if have != want:
        message = "pairs: node and java here are not bench/runtime-machine.txt's:\n  here: " + \
                  "\n        ".join(h or "nothing at the recorded path" for h in have) + "\n  recorded: " + "\n            ".join(want)
        if not opts["unpinned"]:
            fail_setup(message)
        print(message.replace("pairs:", "pairs: unpinned,", 1))
        have = [tool_identity("node"), tool_identity("java")]
    if None in have:
        fail_setup("pairs: no node or no java on this machine")
    return have


def runtime_line(teqs, opts):
    tools = check_runtimes(opts)
    sizes = quick_sizes()
    # The programs are bench/runtime's, which bench/runtime.sh's sizes table has to list alike; every one of them
    # has its four rows in bench/runtime-budgets.txt, whatever else that file says.
    inventory = sorted(f[:-len(".scala")] for f in os.listdir(os.path.join(ROOT, "bench/runtime")) if f.endswith(".scala"))
    if inventory != sorted(sizes):
        fail_setup(f"pairs: bench/runtime holds {' '.join(inventory)} and bench/runtime.sh's sizes {' '.join(sorted(sizes))}")
    frozen = frozen_rows(os.path.join(ROOT, "bench/runtime-budgets.txt"), 4)
    every = {(p, t, m) for p in inventory for t, _ in RUNTIMES for m in ("steady", "wall")}
    if set(frozen) != every:
        fail_setup("pairs: bench/runtime-budgets.txt's rows are not every program's four: "
                   + " ".join(sorted(f"{'-' if r in every else '+'}{' '.join(r)}" for r in set(frozen) ^ every)))
    programs = inventory
    if opts["programs"]:
        programs = [p for p in programs if p in opts["programs"]]
    out_dir = opts["out"]
    flags = java_flags()
    # Both binaries link teq-jvm against the one jar, the head's only JVM mode and master's under
    # --std=scala-library, which a master from before the lean JVM mode's retirement needs.
    scala_library = scala_library_jar()
    src_dir = os.path.join(out_dir, "sources")
    os.makedirs(src_dir, exist_ok=True)
    for p in programs:
        rounds, k = sizes[p]
        text = open(os.path.join(ROOT, f"bench/runtime/{p}.scala")).read()
        default = re.search(r'^  val defaults = "(\d+) ', text, re.M)
        if not default or default.group(1) != rounds:
            fail_setup(f"pairs: bench/runtime/{p}.scala's default rounds are not its quick size's {rounds}, "
                       f"which tests/cases/bench_{p}.expected's checksum is of")
        quick, n = re.subn(r'^  val defaults = ".*"$', f'  val defaults = "{rounds} {k} 1"', text, flags=re.M)
        if n != 1:
            fail_setup(f"pairs: no defaults line in bench/runtime/{p}.scala")
        with open(os.path.join(src_dir, f"{p}.scala"), "w") as f:
            f.write(quick)
    # The artifacts of each binary in a directory of its own, built afresh: nothing is reused by date.
    artifacts = {}
    for side in SIDES:
        side_dir = os.path.join(out_dir, "artifacts", side)
        shutil.rmtree(side_dir, ignore_errors=True)
        os.makedirs(side_dir)
        env = side_env(side, opts, out_dir)
        for p in programs:
            for toolchain, _ in RUNTIMES:
                artifact = os.path.join(side_dir, f"{p}.{toolchain}" + (".jar" if toolchain == "teq-jvm" else ".js"))
                cmd = [teqs[side], *compiler_words(teqs[side]), "build", os.path.join(src_dir, f"{p}.scala"), "-o", artifact]
                if toolchain == "teq-jvm":
                    cmd[-2:-2] = ["--target", "jvm", "--std=scala-library", "--classpath", scala_library]
                try:
                    b = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=BUILD_TIMEOUT, env=env)
                except subprocess.TimeoutExpired:
                    fail_setup(f"pairs: {side}'s build of {p} ({toolchain}) timed out")
                if b.returncode != 0:
                    print(f"FAIL {p} {toolchain}: {side}'s build exited {b.returncode}: {(b.stdout + b.stderr).strip()[-300:]}")
                    sys.exit(1)
                artifacts[(side, p, toolchain)] = artifact
    cells = [f"{p}.{t}" for p in programs for t, _ in RUNTIMES]
    rows = [(f"{p}.{t}", m) for p in programs for t, _ in RUNTIMES for m in ("steady", "wall")]
    wanted = {(f"{p}.{t}", m) for p, t, m in frozen if p in programs}
    if set(rows) != wanted:
        fail_setup("pairs: bench/runtime-budgets.txt's rows are not the line's: " + " ".join(sorted(f"{c} {m}" for c, m in set(rows) ^ wanted)))
    expected = {}
    for p in programs:
        path = os.path.join(ROOT, f"tests/cases/bench_{p}.expected")
        if not os.path.exists(path):
            fail_setup(f"pairs: no {path}")
        expected[p] = open(path, "rb").read()
    scratch = os.path.join(out_dir, "run")
    os.makedirs(scratch, exist_ok=True)

    node, java = (t.split(" ")[1] for t in tools)

    def run_one(side, cell):
        p, toolchain = cell.split(".")
        artifact = artifacts[(side, p, toolchain)]
        cmd = [node, artifact] if toolchain == "teq-dev" else [java] + flags + ["-cp", artifact + os.pathsep + scala_library, "TeqMain"]
        out_path, err_path = os.path.join(scratch, "out"), os.path.join(scratch, "err")
        wall, code, _ = harness.run_once(cmd, RUN_TIMEOUT, out_path, err_path)
        if code != 0:
            return None, f"exit {code}: {open(err_path, errors='replace').read()[-300:]}"
        if open(out_path, "rb").read() != expected[p]:
            return None, f"the output differs from tests/cases/bench_{p}.expected"
        times = harness.bench_line(err_path)
        if times is None:
            return None, "no bench line on stderr"
        return {"wall": round(wall, 2), "steady": times[2]}, None

    return cells, rows, run_one, tools


def run_line(kind, master, head, opts):
    label = opts["label"] or kind
    opts["out"] = opts["out"] or os.path.join(ROOT, "out", "pairs", label)
    opts["cycles"] = opts["cycles"] or CYCLES
    limit = opts["limit"] or LIMIT[kind]
    if kind != "budget" and (opts["affinity"] != "given" or opts["aggregate"]):
        fail_setup("pairs: --affinity cores and --aggregate are the budget line's alone")
    if opts["aggregate"] and opts["ceilings"]:
        fail_setup("pairs: --aggregate judges the head against master, not under --ceilings")
    base_tolerance = opts["tolerance"] if opts["tolerance"] is not None else AGGREGATE_TOLERANCE if opts["aggregate"] else TOLERANCE[kind]
    ceilings = read_ceilings(opts["ceilings"]) if opts["ceilings"] else None

    def tolerances(cell, metric):
        if ceilings is None:
            return base_tolerance
        return (ceilings.get(cell, ceilings["*"]) - 1) * 100

    teqs = {"master": os.path.abspath(master), "head": os.path.abspath(head)}
    for side, teq in teqs.items():
        if not os.access(teq, os.X_OK):
            fail_setup(f"pairs: {side}'s binary {teq} is missing")
    os.makedirs(opts["out"], exist_ok=True)
    runs_file = os.path.join(opts["out"], "runs.jsonl")
    if os.path.exists(runs_file):
        os.remove(runs_file)
    shape = None
    if kind == "budget":
        opts["kept"], affinity, shape, opts["cpus"] = affinity_of(opts["affinity"])
    tools = None
    if kind == "budget":
        cells, rows, run_one = budget_line(teqs, opts)
    elif kind == "api":
        cells, rows, run_one = api_line(teqs, opts)
    else:
        cells, rows, run_one, tools = runtime_line(teqs, opts)
    header = {"line": label, "kind": kind, "master": version_of(teqs["master"]), "head": version_of(teqs["head"]),
              "machine": machine_identity(), "cycles": opts["cycles"], "limit": limit, "tolerance": base_tolerance,
              "ceilings": opts["ceilings"], "start": opts["start"], "reverse": opts["reverse"], "rule": RULE, "band": BAND, "trim": TRIM,
              "head_env": opts["head_env"], "tools": tools, "when": datetime.datetime.now().isoformat(timespec="seconds"),
              "affinity": affinity if kind == "budget" else None, "shape": shape, "aggregate": opts["aggregate"]}
    with open(os.path.join(opts["out"], "line.json"), "w") as f:
        json.dump(header, f, indent=1)
    what = f"the aggregate of {len(cells)} cells' type phase" if opts["aggregate"] else f"{len(rows)} rows"
    print(f"{label}: head {header['head']} against master {header['master']} on {header['machine']}; "
          f"{what}, {opts['cycles']} cycles, {rule_text(limit) if not opts['aggregate'] else 'the median at ' + format(base_tolerance, 'g') + ' points'}"
          + (f", head env {opts['head_env']}" if opts["head_env"] else ""))
    if kind == "budget":
        print(f"{label}: {affinity}")
    control = None
    if kind == "budget" and ceilings is None and not opts["aggregate"]:
        def control():
            """Master against a byte copy of itself, the same shape and cycles, in out/control."""
            out_dir = os.path.join(opts["out"], "control")
            os.makedirs(out_dir, exist_ok=True)
            copy = os.path.join(out_dir, "teq-master-copy")
            shutil.copyfile(teqs["master"], copy)
            os.chmod(copy, 0o755)
            binaries = {"master": teqs["master"], "head": copy}
            return (lambda side, cell: run_one(side, cell, binaries, out_dir)), out_dir
    tol = "the reference's ceilings" if ceilings else f"{base_tolerance:.0f}%"
    return measure_and_judge(label, cells, rows, run_one, opts, tolerances, limit, tol, shape, control)


AGGREGATE_TOLERANCE = 3.0


def measure_and_judge(label, cells, rows, run_one, opts, tolerances, limit, tol, shape, control=None):
    """A line's runs into opts["out"]/runs.jsonl, judged, the inconclusive cells measured again, each row printed
    (under a red row of a line with a control, the control's reading), and the verdict line; its exit status."""
    runs_file = os.path.join(opts["out"], "runs.jsonl")
    started = time.monotonic()
    load_start, cpu_start = load1(), own_cpu()
    errors = measure_attempt(1, cells, opts, run_one, runs_file, started)
    if errors:
        print(f"FAIL {errors[0]}")
        print(f"{label}: a run failed, nothing judged")
        return 1
    runs = [json.loads(l) for l in open(runs_file)]
    ending = (f"host load {load_start} at the start and {{load}} at the end, the machine's own CPU {cpu_start}% and {{cpu}}%"
              + (f" ({shape})" if shape else ""))
    if opts["aggregate"]:
        return aggregate_report(label, cells, runs, opts, tolerances(None, "type"), started, ending)
    judged = judge_rows(runs, rows, tolerances, limit)
    attempt_of = {row: 1 for row in rows}
    again = sorted({cell for (cell, metric), j in judged.items() if j[0] == "inconclusive"}, key=cells.index)
    if again and opts["rerun"]:
        print(f"{label}: {len(again)} cells inconclusive, measured again: {' '.join(again)}")
        errors = measure_attempt(2, again, opts, run_one, runs_file, started)
        if errors:
            print(f"FAIL {errors[0]}")
            print(f"{label}: a run failed, nothing judged")
            return 1
        second = [json.loads(l) for l in open(runs_file) if json.loads(l)["attempt"] == 2]
        for row, j in judge_rows(second, [r for r in rows if r[0] in again and judged[r][0] == "inconclusive"], tolerances, limit).items():
            judged[row] = j
            attempt_of[row] = 2
    red = [row for row in rows if judged[row][0] in ("over", "inconclusive")]
    controls = run_control(red, control, opts, tolerances, limit, started) if red and control else {}
    for row in rows:
        print(report_row(row[0], row[1], judged[row], tolerances(*row), attempt_of[row]))
        if row in controls:
            print(controls[row])
    counts = {v: sum(1 for j in judged.values() if j[0] == v) for v in ("within", "over", "inconclusive", "missing", "mixed")}
    seconds = time.monotonic() - started
    failed = counts["over"] + counts["missing"] + counts["mixed"]
    print(f"{label}: {counts['within']} of {len(rows)} rows within {tol}, {failed} over, "
          f"{counts['inconclusive']} inconclusive; {opts['cycles']} cycles, {rule_text(limit)}, {seconds:.0f} s, "
          + ending.format(load=load1(), cpu=own_cpu()))
    if failed:
        return 1
    return 3 if counts["inconclusive"] else 0


def run_control(red, control, opts, tolerances, limit, started):
    """Master against a byte copy of itself on the red rows' cells, the same shape, cycles and machine: per red row
    the line printed under it. The rows' verdicts stay the head's."""
    run_one, out_dir = control()
    copts = dict(opts, out=out_dir)
    cells = list(dict.fromkeys(cell for cell, _ in red))
    path = os.path.join(out_dir, "control.jsonl")
    if os.path.exists(path):
        os.remove(path)
    errors = measure_attempt(1, cells, copts, run_one, path, started)
    if errors:
        return {row: f"  control, master against a copy: not measured ({errors[0]})" for row in red}
    judged = judge_rows([json.loads(l) for l in open(path)], red, tolerances, limit)
    lines = {}
    for row in red:
        v, med, spread, means = judged[row]
        if v in ("missing", "mixed"):
            lines[row] = f"  control, master against a copy: {v}"
        elif RULE == "band":
            low, high = (med * math.exp(-BAND * spread) - 1) * 100, (med * math.exp(BAND * spread) - 1) * 100
            lines[row] = f"  control, master against a copy: {(med - 1) * 100:+.1f}% band {low:+.1f}..{high:+.1f}%"
        else:
            lines[row] = f"  control, master against a copy: {(med - 1) * 100:+.1f}% dispersion {spread:.3f}"
    return lines


def aggregate_means(runs, cells):
    """Per complete cycle of the first attempt, the sum over the cells of the head's faster run over the sum of
    master's (owner-shared budget-affinity/aggregate.py's rule)."""
    by = {}
    for r in runs:
        if r["cycle"] >= 0 and r.get("attempt", 1) == 1 and "type" in r["values"]:
            by.setdefault(r["cycle"], {}).setdefault((r["cell"], r["side"]), []).append(r["values"]["type"])
    means = []
    for c in sorted(by):
        d = by[c]
        if all((cell, side) in d for cell in cells for side in SIDES):
            master = sum(min(d[(cell, "master")]) for cell in cells)
            means.append(sum(min(d[(cell, "head")]) for cell in cells) / master if master > 0 else math.inf)
    return means


def aggregate_report(label, cells, runs, opts, tolerance, started, ending):
    """`--aggregate`'s one row: the median of the cycles' sums, over when it passes the tolerance in points."""
    sets = sorted({r["cpus"] for r in runs if r.get("cpus") is not None})
    means = aggregate_means(runs, cells)
    if len(sets) > 1:
        verdict_word, line = "over", f"FAIL aggregate type: its runs ran on two sets of CPUs, {' and '.join(sets)}"
    elif not means:
        verdict_word, line = "over", "FAIL aggregate type: no complete cycle"
    else:
        med = statistics.median(means)
        verdict_word = "over" if (med - 1) * 100 > tolerance else "within"
        cycles = " ".join(f"{(m - 1) * 100:+.2f}" for m in means)
        line = (f"{'FAIL' if verdict_word == 'over' else 'ok'} aggregate type: {(med - 1) * 100:+.2f} points (tolerance {tolerance:g} "
                f"points), the median of {len(means)} cycles {cycles}")
    print(line)
    seconds = time.monotonic() - started
    print(f"{label}: the aggregate of {len(cells)} cells' type phase {verdict_word} {tolerance:g} points; {opts['cycles']} cycles, "
          f"{seconds:.0f} s, " + ending.format(load=load1(), cpu=own_cpu()))
    return 1 if verdict_word == "over" else 0


def header_of(path):
    """The line.json beside a runs.jsonl, or the gate's copy of it, <line>.line.json beside <line>.runs.jsonl."""
    beside = os.path.join(os.path.dirname(path), "line.json")
    return json.load(open(beside if path.endswith("/runs.jsonl") or not path.endswith(".runs.jsonl") else path[:-len(".runs.jsonl")] + ".line.json"))


def record_problems(runs, cycles):
    """Why recorded runs are not a whole record of `cycles` cycles, one a named line, or none: a cell or a metric whose
    measured cycles are fewer (a pair or a side missing), and a timing that is not a finite number above zero."""
    problems = []
    by = {}
    for r in runs:
        if r.get("cycle", -1) < 0:
            continue
        for metric, value in (r.get("values") or {}).items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                problems.append(f"{r.get('cell')} {metric}: cycle {r.get('cycle')} pair {r.get('pair')} {r.get('side')}: a timing of {value!r}")
            by.setdefault((r.get("cell"), metric), set()).add((r.get("cycle"), r.get("pair"), r.get("side")))
    for (cell, metric), seen in sorted(by.items()):
        whole = sum(1 for c in range(cycles) if all((c, pair, side) in seen for pair in (1, 2) for side in SIDES))
        if whole < cycles:
            problems.append(f"{cell} {metric}: {whole} whole cycles of {cycles} (a pair or a side missing)")
    if not by:
        problems.append("no measured run")
    return problems


def judge_file(path, opts):
    header = header_of(path)
    kind = header["kind"]
    runs = [json.loads(l) for l in open(path)]
    cycles = opts["cycles"]
    first = [r for r in runs if r["attempt"] == 1 and (cycles is None or r["cycle"] < cycles)]
    limit = opts["limit"] or header["limit"]
    tolerance = opts["tolerance"] if opts["tolerance"] is not None else header["tolerance"]
    shape = f" ({header['shape']})" if header.get("shape") else ""
    # recorded runs judged again only where they are a whole record: never "within" over data that is not
    problems = record_problems(first, cycles or header["cycles"])
    if problems:
        for problem in problems[:20]:
            print(f"FAIL {problem}")
        print(f"{header['line']} ({kind}): the record is not whole ({len(problems)} problems): nothing judged{shape}")
        return 1
    if header.get("aggregate"):
        cells = list(dict.fromkeys(r["cell"] for r in first))
        return aggregate_report(header["line"], cells, first, {"cycles": cycles or header["cycles"]}, tolerance, time.monotonic(),
                                "judged again from " + path.replace("{", "{{").replace("}", "}}") + shape)
    rows = rows_of(first)
    judged = judge_rows(first, rows, lambda c, m: tolerance, limit)
    for row in rows:
        print(report_row(row[0], row[1], judged[row], tolerance, 1))
    counts = {v: sum(1 for j in judged.values() if j[0] == v) for v in ("within", "over", "inconclusive", "mixed")}
    print(f"{header['line']} ({kind}): {counts['within']} within {tolerance}%, {counts['over'] + counts['mixed']} over, "
          f"{counts['inconclusive']} inconclusive, {rule_text(limit)}{shape}")
    return 1 if counts["mixed"] else 0


def row_class(kind, runs, row):
    cell, metric = row
    if kind == "runtime":
        return f"{cell.split('.')[1]} {metric}"
    ms = statistics.median(r["values"][metric] for r in runs if r["cell"] == cell and r["side"] == "master")
    return "type under 10 ms" if ms < 10 else "type 10 to 100 ms" if ms < 100 else "type over 100 ms"


def calibrate(paths, opts):
    """Runs of one binary against itself (or two builds of one commit): every window of N consecutive
    cycles of a sequence stands for a gate run of N cycles. Per class of rows and N, the windows' median
    change at quantiles, then the verdicts a gate would give them: under the band rule for 1.5 to 3
    standard errors, under the range rule for limits of 1.2 to 1.6 (--trim the cycles left out at each
    end); --band or --limit names one."""
    per = {}
    floors = {}
    for path in paths:
        header = header_of(path)
        runs = [json.loads(l) for l in open(path) if json.loads(l)["attempt"] == 1]
        for row in rows_of(runs):
            means = cycle_means(runs, *row)
            klass = row_class(header["kind"], runs, row)
            for n in (3, 5, 7):
                for s in range(0, len(means) - n + 1):
                    per.setdefault((header["kind"], klass, n), []).append(means[s:s + n])
                    floors.setdefault((header["kind"], klass, n), []).append(FLOOR.get(floor_class(*row), 0.0))
    q = lambda xs, f: xs[min(len(xs) - 1, int(f * len(xs)))]
    settings = [("band", k, None) for k in ([opts["band"]] if opts["band"] else [1.5, 2.0, 2.5, 3.0])]
    settings += [("range", None, l) for l in ([opts["limit"]] if opts["limit"] else [1.2, 1.3, 1.4, 1.5, 1.6])]
    for (kind, klass, n), windows in sorted(per.items()):
        tolerance = opts["tolerance"] if opts["tolerance"] is not None else TOLERANCE[kind]
        meds = sorted((statistics.median(w) - 1) * 100 for w in windows)
        print(f"{kind}, {klass}, N={n}: {len(windows)} windows; median change 1% {q(meds, .01):+.2f}%, "
              f"99% {q(meds, .99):+.2f}%, largest {meds[-1]:+.2f}%; over {tolerance}%: {sum(1 for m in meds if m > tolerance)}")
        for rule, k, limit in settings:
            if rule == "range":
                global TRIM
                saved, TRIM = TRIM, opts["trim"] or 0
            vs = [verdict(w, tolerance, limit, rule, k, floor)[0] for w, floor in zip(windows, floors[(kind, klass, n)])]
            if rule == "range":
                TRIM = saved
            what = f"band {k}" if rule == "band" else f"range {limit}" + (f" trim {opts['trim']}" if opts["trim"] else "")
            print(f"    {what}: {vs.count('inconclusive')} inconclusive, {vs.count('over')} over")
    return 0


def floors(paths):
    """Per floor class, the standard deviation of the log medians of every window of CYCLES consecutive cycles
    of the sequences given, the band rule's floor."""
    medians = {}
    for path in paths:
        runs = [json.loads(l) for l in open(path) if json.loads(l)["attempt"] == 1]
        for row in rows_of(runs):
            means = cycle_means(runs, *row)
            for s in range(0, len(means) - CYCLES + 1):
                medians.setdefault(floor_class(*row), []).append(math.log(statistics.median(means[s:s + CYCLES])))
    for klass, xs in sorted(medians.items()):
        print(f"{klass}: {len(xs)} windows of {CYCLES} cycles, the medians' standard deviation {statistics.stdev(xs) * 100:.2f}%"
              f" (largest {max(abs(x) for x in xs) * 100:.2f}%)")
    return 0


def sources_key(rev):
    """The gate's key of what a binary is built from (tests/gate.sh's sources): the hash of the compiler's trees at the revision."""
    try:
        tree = subprocess.run(["git", "-C", ROOT, "ls-tree", rev, "--", "src", "std", "runtime", "build.rs", "Cargo.toml",
                               "Cargo.lock", ".cargo", "rust-toolchain.toml"], capture_output=True, text=True, check=True).stdout
        return subprocess.run(["git", "-C", ROOT, "hash-object", "--stdin"], input=tree, capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return None


def same_sources(a, b):
    """a names b, or both revisions build the same compiler sources (a binary labelled with a commit a rewrite of master renamed)."""
    if a.startswith(b) or b.startswith(a):
        return True
    ka, kb = sources_key(a), sources_key(b)
    return ka is not None and ka == kb


def advance_line(path):
    """Printed only from a whole comparison: every row bench/reference.txt names with all its cycles, the old
    side the reference the file names, the new side a plain build of a named revision."""
    header = header_of(path)
    reference_file = os.path.join(ROOT, "bench/reference.txt")
    wanted = next((l.split()[1:] for l in open(reference_file) if l.startswith("rows ")), [])
    old, new = header["master"].split(), header["head"].split()
    current = reference_of(reference_file)
    if len(old) != 3 or not current or not same_sources(old[2], current):
        fail_setup(f"pairs: the old side is {header['master']}, not the reference {current} that bench/reference.txt names")
    if len(new) != 3:
        fail_setup(f"pairs: the new side is {header['head']}, not a plain build of a named revision")
    runs = [json.loads(l) for l in open(path) if json.loads(l)["attempt"] == 1]
    ratios = []
    for cell in wanted:
        means = cycle_means(runs, cell, "type")
        if len(means) < header["cycles"]:
            fail_setup(f"pairs: {cell} has {len(means)} complete cycles of {header['cycles']}; nothing advanced")
        ratios.append(f"{cell}={statistics.median(means):.4f}")
    if not wanted:
        fail_setup("pairs: bench/reference.txt names no rows")
    print(f"advance {new[2]} {datetime.date.today()} " + " ".join(ratios))
    return 0


def self_test():
    """The affinity, the CPUs' records, the control and the aggregate on planted topologies and planted runs, no binary
    run: each red plant held to its own line. Exits 1 on a failure."""
    import contextlib
    import io
    import tempfile
    fails, total = [], 0

    def check(what, ok, got=""):
        nonlocal total
        total += 1
        if not ok:
            fails.append(f"{what}: {got}")

    with tempfile.TemporaryDirectory() as d:
        def topology(name, siblings):
            """A planted sysfs: per CPU its thread_siblings_list's text, None for a file missing, 0 for one unreadable."""
            root = os.path.join(d, name)
            for cpu, text in siblings.items():
                os.makedirs(os.path.join(root, f"cpu{cpu}", "topology"))
                if text is not None:
                    path = os.path.join(root, f"cpu{cpu}", "topology", "thread_siblings_list")
                    open(path, "w").write(f"{text if text != 0 else cpu}\n")
                    if text == 0:
                        os.chmod(path, 0)
            return root

        def cgroup(name, text):
            root = os.path.join(d, name)
            os.makedirs(root)
            open(os.path.join(root, "cpu.max"), "w").write(text + "\n")
            return root

        free, settable = cgroup("cg-free", "max 100000"), (lambda cpus: None)
        allowed = {0, 1, 2, 3, 16, 17, 18, 19}
        gate = {c: f"{c % 16},{c % 16 + 16}" for c in allowed}
        kept, text, shape, cpus = affinity_of("cores", allowed, topology("gate", gate), free, settable, {})
        check("a planted topology keeps 0-3 of 0-3,16-19", kept == {0, 1, 2, 3} and shape == "cores: 4" and cpus == "0-3" and
              text == "affinity cores: 0-3 of 0-3,16-19 (4 cores), cpu.max max, TEQ_WORKERS unset", text)
        kept, text, shape, cpus = affinity_of("given", allowed, topology("given", gate), free, settable, {"TEQ_WORKERS": "3"})
        check("as given by the option: the given set, said", kept is None and shape == "as given: 8" and cpus == "0-3,16-19" and
              text == "affinity as given (8 CPUs: 0-3,16-19), cpu.max max, TEQ_WORKERS 3", text)
        kept, text, shape, _ = affinity_of("cores", allowed, topology("missing", {**gate, 17: None}), free, settable, {})
        check("a topology file missing: as given, said", kept is None and shape == "as given: 8" and
              text.startswith("affinity as given (cpu17: No such file or directory)"), text)
        kept, text, _, _ = affinity_of("cores", allowed, topology("malformed", {**gate, 2: "two,eighteen"}), free, settable, {})
        check("a topology that does not parse: as given, said", kept is None and text.startswith("affinity as given (cpu2: siblings 'two,eighteen' do not parse)"), text)
        if os.geteuid() != 0:
            kept, text, _, _ = affinity_of("cores", allowed, topology("unreadable", {**gate, 3: 0}), free, settable, {})
            check("a topology unreadable: as given, said", kept is None and text.startswith("affinity as given (cpu3: Permission denied)"), text)
        else:
            print("skipped (root reads any file): a topology unreadable")
        kept, text, shape, _ = affinity_of("cores", {0, 1, 2, 3}, topology("own", {c: f"{c}" for c in range(4)}), free, settable, {})
        check("one thread of each core already: said", kept is None and shape == "cores: 4" and
              text.startswith("affinity: one thread of each core already (4)"), text)
        kept, text, _, _ = affinity_of("cores", allowed, topology("refused", gate), free, lambda cpus: "[Errno 22] Invalid argument", {})
        check("a set the call refuses: as given, said", kept is None and text.startswith("affinity as given (not settable: [Errno 22] Invalid argument)"), text)
        kept, text, _, _ = affinity_of("cores", allowed, topology("quota", gate), cgroup("cg-quota", "200000 100000"), settable, {})
        flags = java_flags('teq_java_flags="-Xss512m -Xshare:auto"\n')
        check("the runtime line's JVM runs without perf data, its logging on stderr, before bench/runtime.sh's flags",
              flags == JVM_FLAGS + ["-Xss512m", "-Xshare:auto"], flags)
        check("a quota below the kept CPUs: said", kept == {0, 1, 2, 3} and "cpu.max 200000/100000 (2 CPUs), below the 4 kept" in text, text)
        here = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []
        if len(here) > 1 and child_cpus(os.getpid()) is not None:
            want = {here[0]}
            p, got = launch(["sleep", "0.05"], want, 30)
            check("a child launched under kept CPUs runs on them, as its own status says", p.returncode == 0 and got == cpu_text(want), got)
            p, got = launch(["sleep", "0.05"], None, 30)
            check("a child launched as given runs on the process's CPUs", got == cpu_text(set(here)), got)
            # the record is the CPUs the child reported: a run on other CPUs than the line's fails the line
            rec = os.path.join(d, "rec.jsonl")
            opts = {"cycles": 1, "start": "master", "reverse": False, "cpus": cpu_text(want)}
            ok = measure_attempt(1, ["c"], opts, lambda side, cell: ({"type": 1.0, "_cpus": cpu_text(want)}, None), rec, time.monotonic())
            cpus = {json.loads(l)["cpus"] for l in open(rec)}
            check("a record carries the CPUs the child reported", ok == [] and cpus == {cpu_text(want)}, cpus)
            os.remove(rec)
            bad = measure_attempt(1, ["c"], opts, lambda side, cell: ({"type": 1.0, "_cpus": cpu_text(set(here))}, None), rec, time.monotonic())
            check("a child that ran on other CPUs than the line's fails the line", bad == [f"c master: the child ran on CPUs {cpu_text(set(here))}, not the line's {cpu_text(want)}"], bad)
        else:
            print("skipped (one CPU, or no /proc): a child's CPUs read from its own status")
        kept, text, _, _ = affinity_of("cores", allowed, topology("nocg", gate), os.path.join(d, "none"), settable, {})
        check("no cpu.max: said unread", kept == {0, 1, 2, 3} and "cpu.max unread (No such file or directory)" in text, text)

        # The records: a row whose runs ran on two sets of CPUs refused, as two binaries would be.
        mixed = [{"attempt": 1, "cycle": c, "pair": p, "side": s, "cell": "giv_2", "cpus": "0-3" if c else "0-3,16-19",
                  "values": {"type": 10.0}} for c in range(7) for p in (1, 2) for s in SIDES]
        judged = judge_rows(mixed, [("giv_2", "type")], lambda c, m: 10.0, 1.3)[("giv_2", "type")]
        line = report_row("giv_2", "type", judged, 10.0, 1)
        check("a row over runs of two sets of CPUs, refused", line == "FAIL giv_2 type: its runs ran on two sets of CPUs, 0-3 and 0-3,16-19", line)

        def line_of(name, factors, aggregate=False, control=True, control_factors=None):
            """A planted line: per cell the head's time over master's (`factors`), master's 100 and 50 ms; the control's
            copy of master over master by `control_factors` (1.0 each by default)."""
            values = {"giv_2": 100.0, "ovl_4": 50.0}

            def planted(factor_of):
                return lambda side, cell: ({"type": values[cell] * (factor_of[cell] if side == "head" else 1.0)}, None)
            out_dir = os.path.join(d, name)
            os.makedirs(out_dir)
            opts = {"out": out_dir, "cycles": 7, "start": "master", "reverse": False, "rerun": True, "aggregate": aggregate, "cpus": "0-3"}
            made = []

            def make_control():
                made.append(1)
                cdir = os.path.join(out_dir, "control")
                os.makedirs(cdir, exist_ok=True)
                return planted(control_factors or {c: 1.0 for c in values}), cdir
            buf = io.StringIO()
            tolerance = AGGREGATE_TOLERANCE if aggregate else 10.0
            with contextlib.redirect_stdout(buf):
                code = measure_and_judge(name, list(values), [(c, "type") for c in values], planted(factors), opts,
                                         lambda c, m: tolerance, 1.3, f"{tolerance:g}%", "cores: 4", make_control if control else None)
            return code, buf.getvalue().splitlines(), made

        code, out, made = line_of("over", {"giv_2": 1.30, "ovl_4": 1.0})
        at = next((i for i, l in enumerate(out) if l.startswith("FAIL giv_2 type: +30.0%")), None)
        check("a planted over row: a control printed under it", code == 1 and at is not None and made == [1] and
              out[at + 1] == "  control, master against a copy: +0.0% band -1.9..+1.9%" and
              sum("control, master against a copy" in l for l in out) == 1, out)
        check("the verdict line ends with the shape", out[-1].endswith("(cores: 4)"), out[-1:])
        # a control that is not quiet reads its own number, the row's red verdict kept: a control that always reported
        # quiet would print +0.0% here
        code, out, made = line_of("loud", {"giv_2": 1.30, "ovl_4": 1.0}, control_factors={"giv_2": 1.40, "ovl_4": 1.0})
        at = next((i for i, l in enumerate(out) if l.startswith("FAIL giv_2 type: +30.0%")), None)
        check("a control that is not quiet: its own reading under the row, the row still red", code == 1 and at is not None and
              out[at + 1].startswith("  control, master against a copy: +40.0% band +3") and "+0.0%" not in out[at + 1], out)
        code, out, made = line_of("green", {"giv_2": 1.0, "ovl_4": 1.0})
        check("a green line: no control", code == 0 and made == [] and not any("control" in l for l in out), out)
        for name, aggregate, pairs, bad in (("missing-pair", True, (1,), None), ("nan", True, (1, 2), float("nan")),
                                            ("missing-pair-rows", False, (1,), None), ("zero", False, (1, 2), 0.0)):
            rd = os.path.join(d, "record-" + name)
            os.makedirs(rd)
            json.dump({"kind": "budget", "line": "budget8" if aggregate else "budget", "cycles": 7, "limit": 1.3, "tolerance": 3 if aggregate else 10,
                       "aggregate": aggregate}, open(os.path.join(rd, "line.json"), "w"))
            with open(os.path.join(rd, "runs.jsonl"), "w") as f:
                for c in range(7):
                    for q in pairs:
                        for s in SIDES:
                            v = bad if bad is not None and s == "head" else 100.0
                            f.write(json.dumps({"attempt": 1, "cycle": c, "pair": q, "side": s, "cell": "a", "cpus": "0-3", "values": {"type": v}}) + "\n")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = judge_file(os.path.join(rd, "runs.jsonl"), {"cycles": None, "limit": None, "tolerance": None})
            said = buf.getvalue()
            check(f"a record not whole ({name}) judged again: refused by name, never within", code == 1 and "the record is not whole" in said
                  and "within" not in said.splitlines()[-1], said.splitlines()[-2:])
        code, out, _ = line_of("shift4", {"giv_2": 1.04, "ovl_4": 1.04}, aggregate=True, control=False)
        check("the aggregate over a planted 4-point shift: over", code == 1 and
              out[0] == "FAIL aggregate type: +4.00 points (tolerance 3 points), the median of 7 cycles " + " ".join(["+4.00"] * 7), out)
        code, out, _ = line_of("shift1", {"giv_2": 1.01, "ovl_4": 1.01}, aggregate=True, control=False)
        check("the aggregate over a planted 1-point shift: within", code == 0 and out[0].startswith("ok aggregate type: +1.00 points (tolerance 3 points)"), out)
    for f in fails:
        print(f"FAIL the pairs self-test on {f}")
    print(f"pairs self-test: {total - len(fails)} passed, {len(fails)} failed")
    return 1 if fails else 0


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) < 2 or sys.argv[1] not in ("budget", "runtime", "api", "judge", "calibrate", "advance", "floors"):
        print(__doc__)
        return 2
    command = sys.argv[1]
    opts, rest = parse_options(sys.argv[2:])
    if command in ("budget", "runtime", "api"):
        if len(rest) != 2:
            fail_setup(f"usage: bench/pairs.py {command} <master teq> <head teq> [options]")
        return run_line(command, rest[0], rest[1], opts)
    if command == "judge":
        return judge_file(rest[0], opts)
    if command == "advance":
        return advance_line(rest[0])
    if command == "floors":
        return floors(rest)
    return calibrate(rest, opts)


if __name__ == "__main__":
    sys.exit(main())
