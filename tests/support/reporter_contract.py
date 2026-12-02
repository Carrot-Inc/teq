"""The reporter's executable contract (tests/reporter-contract/README.md): the design reader's 69 programs, each held to
scalac 3.8.4's ORDERED record, and this compiler's observation at one worker and at eight forced workers held as the
listed line where it differs. Nothing here decides a diagnostic: it observes, compares and plants.

A RECORD (scalac's, or this compiler's) is what a reader of the build sees, in order:
- `diagnostics`: every diagnostic printed, a list `[level, file, line, column, message lines]`; the level `error`,
  `warning`, `info` or `migration warning`; a diagnostic of no place `["unplaced", null, 0, 0, message lines]` (scalac's
  console prints such a diagnostic bare, with no level: the count lines carry the levels' totals);
- `counts`: the count lines printed (`1 warning found`, `2 errors found`, and this compiler's own forms), in order;
- `exit`: the build's exit status;
- `errors issued`: scalac's from its `N errors found` line (0 where none is printed); this compiler's from its
  `--diagnostics` outcome record (`errors`; a build that writes NO outcome record issued 0, which is what a reader of
  the record file is told);
- at eight workers, whether the build was typed again by one worker (`TEQ_SERIAL_TRACE=1`: the reason's first line)
  is READ and REPORTED (the run's last lines name the cases) but NOT BOUND: it follows the workers' schedule (case
  61 fell back in some runs and not in others, as the design reader also saw), so a listed line binding it would be
  a flaky line.
Legs: `scalac` (plain) and `scalac-suppressed` (`-Yshow-suppressed-errors`: the diagnostics scalac's reporter hid,
shown) are scalac's own records; `teq-1` and `teq-8` are this compiler's, judged against `scalac`.

A LISTED LINE (pending.txt) binds the whole observation, and its reason is RECOMPUTED from the observation and the
record (`reason`), so that its prose cannot say another difference than the one bound (`validate_pending`)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "scala3-typing"))
from harness import SCALAC_BARE, SCALAC_BOX, SUMMARY, TEQ_HEAD, TEQ_UNPLACED, scalac_diagnostics  # noqa: E402

FIXTURES = ROOT / "tests" / "reporter-contract"
ORACLE_HEADER = "scalac 3.8.4 status"
ORACLE_LEGS = ("scalac", "scalac-suppressed")
TEQ_LEGS = ("teq-1", "teq-8")
BOUND = 300
# What scala-cli and scalac print beside the record: the build's own lines.
CHATTER = re.compile(r"^(Compiling project|Compiled project|Error compiling project|Compilation failed|Downloading|"
                     r"Downloaded|Warning: setting .* as the project root|\s*scalac -help\s+gives more information)")
FRAME = re.compile(r"^(\d+ |\s+)\|")
TYPED_AGAIN = re.compile(r"^teq: typed again by one worker: (.*)$")
# The cases whose eight-worker build was typed again by one worker in this run (reported, not bound).
TYPED_AGAIN_SEEN = {}


class Case:
    def __init__(self, row):
        self.name, self.target, sflags, tflags, library, self.source, self.shape, self.claim = row.split("\t")
        self.sflags = [] if sflags == "-" else sflags.split(" ")
        self.tflags = [] if tflags == "-" else tflags.split(" ")
        self.library = library == "yes"

    def files(self):
        if self.source != "-":
            return [ROOT / self.source]
        return sorted((FIXTURES / "cases" / self.name).iterdir())


def cases():
    lines = (FIXTURES / "cases.tsv").read_text().splitlines()
    if lines[:1] != ["# case\ttarget\tscalac flags\tteq flags\tlibrary\tsource\tshape\tclaim"]:
        raise ValueError("cases.tsv: unexpected header")
    found = [Case(line) for line in lines[1:] if line]
    names = Counter(c.name for c in found)
    doubled = [n for n, k in names.items() if k > 1]
    if doubled:
        raise ValueError(f"cases.tsv: doubled {doubled}")
    for c in found:
        if c.source == "-" and not (FIXTURES / "cases" / c.name).is_dir():
            raise ValueError(f"{c.name}: no sources")
    on_disk = {p.name for p in (FIXTURES / "cases").iterdir()}
    stray = on_disk - {c.name for c in found if c.source == "-"}
    if stray:
        raise ValueError(f"cases/: stray {sorted(stray)}")
    return found


def unplaced_text(text):
    """scalac's bare lines (a diagnostic of no place, printed with no box), outside the boxes, the count lines and the
    build's own chatter."""
    out, in_box = [], False
    for line in text.replace("\r", "").split("\n"):
        if SCALAC_BOX.match(line) or SCALAC_BARE.match(line):
            in_box = True
            continue
        if in_box and FRAME.match(line):
            continue
        in_box = False
        if not line.strip() or SUMMARY.match(line.strip()) or CHATTER.match(line):
            continue
        out.append(line.strip())
    return out


def scalac_record(text, code):
    """scalac's record from its console text (`-color:never`): the boxes in order, a bare box or a bare line of no
    place as `unplaced`, the count lines, the exit, the errors issued."""
    diagnostics = []
    boxes = scalac_diagnostics(text)
    bare = iter(unplaced_text(text))
    # The bare lines stand where scalac printed them: before the count lines, after the boxes printed before them.
    order = []
    lines = text.replace("\r", "").split("\n")
    box_i, in_box = 0, False
    for line in lines:
        if SCALAC_BOX.match(line) or SCALAC_BARE.match(line):
            order.append(("box", box_i))
            box_i += 1
            in_box = True
            continue
        if in_box and FRAME.match(line):
            continue
        in_box = False
        if line.strip() and not SUMMARY.match(line.strip()) and not CHATTER.match(line):
            order.append(("bare", next(bare)))
    stream, box_i, in_box, bare_i = [], 0, False, 0
    bare_texts = unplaced_text(text)
    for line in lines:
        if SCALAC_BOX.match(line) or SCALAC_BARE.match(line):
            level, file, line_no, col, _ = boxes[box_i]
            stream.append(["diagnostic", "unplaced" if file is None else level, file, line_no, col])
            box_i += 1
            in_box = True
            continue
        if in_box and FRAME.match(line):
            continue
        in_box = False
        if SUMMARY.match(line.strip()):
            stream.append(["count", line.strip()])
        elif line.strip() and not CHATTER.match(line):
            stream.append(["diagnostic", "unplaced", None, 0, 0])
            bare_i += 1
    for kind, value in order:
        if kind == "box":
            level, file, line_no, col, msg = boxes[value]
            if file is None:
                diagnostics.append(["unplaced", None, 0, 0, list(msg)])
            else:
                diagnostics.append([level, file, line_no, col, list(msg)])
        else:
            diagnostics.append(["unplaced", None, 0, 0, [value]])
    counts = [l.strip() for l in lines if SUMMARY.match(l.strip())]
    errors = next((int(c.split()[0]) for c in counts if re.match(r"^\d+ errors? found$", c)), 0)
    return {"diagnostics": diagnostics, "counts": counts, "exit": code, "errors issued": errors, "stream": stream}


def teq_console(text):
    """This compiler's console stream: each diagnostic's head (`path:line:col: level: ...`, or `level: ...` of no place)
    and each count line, in the order printed."""
    out = []
    for line in text.replace("\r", "").split("\n"):
        head = TEQ_HEAD.match(line)
        bare = None if head else TEQ_UNPLACED.match(line)
        if head:
            out.append(["diagnostic", head.group(4), os.path.basename(head.group(1)), int(head.group(2)), int(head.group(3))])
        elif bare:
            out.append(["diagnostic", "unplaced", None, 0, 0])
        elif SUMMARY.match(line.strip()):
            out.append(["count", line.strip()])
    return out


def console_agrees(record):
    """Whether the console printed the diagnostics the `--diagnostics` file lists, at the same places, in the same
    order (a reporter that keeps the file and prints nothing, or prints otherwise, is red by this name)."""
    return [d[1:] for d in record["stream"] if d[0] == "diagnostic"] == [d[:4] for d in record["diagnostics"]]


def teq_record(stderr, code, records, threads):
    """This compiler's record: the diagnostics as its `--diagnostics` file lists them (in the order shown), the count
    lines of its console, the exit, the errors its outcome record says it issued (0 without one) and, at eight
    workers, whether it was typed again by one worker."""
    diagnostics, outcome = [], None
    for line in records:
        x = json.loads(line)
        if x["severity"] == "outcome":
            outcome = x
            continue
        message = [l.strip() for l in x.get("message", "").replace("\r", "").split("\n")]
        while message and not message[-1]:
            message.pop()
        if x.get("file"):
            diagnostics.append([x["severity"], os.path.basename(x["file"]), x.get("line") or 0, x.get("col") or 0, message])
        else:
            diagnostics.append(["unplaced", None, 0, 0, message])
    lines = stderr.replace("\r", "").split("\n")
    record = {"diagnostics": diagnostics, "counts": [l.strip() for l in lines if SUMMARY.match(l.strip())], "exit": code,
              "errors issued": outcome["errors"] if outcome else 0, "stream": teq_console(stderr)}
    if threads == 8:
        again = next((m.group(1) for m in map(TYPED_AGAIN.match, lines) if m), None)
        if again is not None:
            record["typed again"] = again.split(":")[0]
    return record


def run(args, cwd, env=None):
    """The command's exit and its ONE stream: standard output and standard error merged where the process is made,
    in the order it emitted them (scalac's console reporter prints infos on standard output and the rest on standard
    error, ConsoleReporter.scala 15-19, 41-43: two streams read apart lose the order)."""
    try:
        p = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=BOUND, env=env)
    except subprocess.TimeoutExpired:
        return None, "", f"timed out after {BOUND} s"
    return p.returncode, p.stdout, ""


def scala_cli(work, files, flags, library, suppressed, out=None):
    args = ["scala-cli", "compile", "-S", "3.8.4", "--server=false", "--jvm", "system", "-q", "--color", "never",
            "--workspace", str(work / "ws"), *map(str, files), *flags]
    if library:
        args += ["--classpath", str(library)]
    if suppressed:
        args += ["--scalac-option", "-Yshow-suppressed-errors"]
    if out:
        args += ["-d", str(out)]
    return run(args, work)


SCALAC = "3.8.4"


def sources_digest(case, leg="scalac"):
    """The digest of the whole reference invocation of a case's record: scalac's version, the mode (plain or with
    -Yshow-suppressed-errors), every option, the sources, and the separate library's identity (its source) for a case
    built over it. A scalac record names it, and --check refuses a record whose invocation has changed since."""
    h = hashlib.sha256()
    h.update(json.dumps({"scalac": SCALAC, "mode": leg, "options": case.sflags, "library": case.library}).encode())
    files = case.files() + ([FIXTURES / "library" / "M.scala"] if case.library else [])
    for f in files:
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def without_sources(obs):
    r = json.loads(obs[1])
    r.pop("sources", None)
    return obs[0], json.dumps(r, sort_keys=True)


def build_library(root):
    """The separate library (library/M.scala), compiled by scalac 3.8.4 before its clients, as the reader's was."""
    lib = root / "library" / "classes"
    if not lib.is_dir():
        work = root / "library"
        work.mkdir(parents=True, exist_ok=True)
        code, out, err = scala_cli(work, [FIXTURES / "library" / "M.scala"], [], None, False, out=lib)
        if code != 0:
            raise ValueError(f"library: scalac exit {code}: {(out + err)[-400:]}")
    # The library is what its clients read: its classes and its pickles, or no record is made over it.
    built = {p.name for p in (lib / "reporterprobe").glob("*")} if (lib / "reporterprobe").is_dir() else set()
    if not {"M.class", "M$.class", "M.tasty"} <= built:
        raise ValueError(f"library: scalac built no library (found {sorted(built)})")
    return lib


# The recorder's control: a case with infos between a warning and an error, its order as a capture made another way
# shows it (the U0 review's five captures with the streams merged where the process was made: first warning, second
# info, third error, fourth info).
RECORDER_CONTROL = {("29_macro_sequence", "scalac-suppressed"): ["warning", "info", "error", "info"]}


# The reference tool's controls, recorded before any case: a program scalac must refuse and one it must warn of,
# each read back as such, so that a tool that prints nothing or accepts everything publishes no record.
CONTROLS = {"refused": ('object Refused { val x: Int = "s" }\n', lambda r: r["exit"] == 1 and any(d[0] == "error" for d in r["diagnostics"])),
            "warned": ("object Warned { def f(o: Option[Int]): Int = o match { case Some(v) => v } }\n",
                       lambda r: r["exit"] == 0 and any(d[0] == "warning" for d in r["diagnostics"]))}


def reference_controls(root):
    for name, (text, right) in CONTROLS.items():
        work = root / "controls" / name
        work.mkdir(parents=True)
        (work / "Main.scala").write_text(text)
        code, out, _ = scala_cli(work, ["Main.scala"], [], None, False)
        record = scalac_record(out, code) if code is not None else None
        if record is None or not right(record):
            raise ValueError(f"the reference tool's control {name!r} read back wrong ({code}): {out[-300:]}")


def stage(root, case, leg):
    work = root / case.name / leg
    work.mkdir(parents=True)
    for f in case.files():
        shutil.copy(f, work / f.name)
    return work, sorted(p for p in work.iterdir() if p.suffix in (".scala", ".java"))


def observe_scalac(root, case, leg, library):
    work, files = stage(root, case, leg)
    code, out, err = scala_cli(work, [f.name for f in files], case.sflags, library, leg == "scalac-suppressed")
    if code is None or code not in (0, 1):
        raise ValueError(f"{case.name} {leg}: scalac ended abnormally ({code}): {(out + err)[-400:]}")
    record = scalac_record(out + err, code)
    record["sources"] = sources_digest(case, leg)
    return "ran", json.dumps(record, sort_keys=True)


def observe_teq(root, case, leg, library):
    work, files = stage(root, case, leg)
    threads = int(leg.split("-")[1])
    args = [os.environ["RC_TEQ"], "compiler", "check", "--target", case.target, *[f.name for f in files], *case.tflags,
            "--diagnostics", "diag.jsonl", "--threads", str(threads)]
    if library:
        args += ["--classpath", f"{library}:{os.environ['RC_LIBRARY']}"]
    elif case.target == "jvm":
        args += ["--classpath", os.environ["RC_LIBRARY"]]
    env = dict(os.environ, TEQ_THREADS=str(threads), TEQ_SERIAL_TRACE="1", NO_COLOR="1")
    code, out, err = run(args, work, env)
    if code is None:
        return "timeout", json.dumps({"exit": None}, sort_keys=True)
    if code not in (0, 1) or "panicked" in err:
        return "abnormal", json.dumps({"exit": code, "stderr": err.strip()[-300:]}, sort_keys=True)
    records = (work / "diag.jsonl").read_text().splitlines() if (work / "diag.jsonl").exists() else []
    record = teq_record(out, code, records, threads)
    if not console_agrees(record):
        console = [d[1:] for d in record["stream"] if d[0] == "diagnostic"]
        return "the console and the diagnostics file disagree", json.dumps({"console": console, "file": [d[:4] for d in record["diagnostics"]]}, sort_keys=True)
    again = record.pop("typed again", None)
    if again is not None:
        TYPED_AGAIN_SEEN[case.name] = again
    return "ran", json.dumps(record, sort_keys=True)


def reason(want, actual):
    """The first difference between scalac's record and this compiler's, in words: what a listed line says, recomputed
    from the two records whenever it is read."""
    if actual == want:
        return ""
    if actual[0] != "ran":
        return actual[0]
    w, a = json.loads(want[1]), json.loads(actual[1])
    if "typed again" in a and {k: v for k, v in a.items() if k != "typed again"} == w:
        return "typed again by one worker"
    wd, ad = w["diagnostics"], a["diagnostics"]
    key = lambda d: (d[0], d[1], d[2], d[3], tuple(d[4]))
    if sorted(map(key, wd)) == sorted(map(key, ad)) and wd != ad:
        return "the order printed"
    place = lambda d: (d[0], d[1], d[2])
    if Counter(map(place, wd)) != Counter(map(place, ad)):
        extra = Counter(map(place, ad)) - Counter(map(place, wd))
        missing = Counter(map(place, wd)) - Counter(map(place, ad))
        if extra and not missing:
            return "a diagnostic scalac does not print"
        if missing and not extra:
            return "a diagnostic of scalac's not printed"
        return "other diagnostics"
    if [(d[0], d[1], d[2], d[3]) for d in wd] != [(d[0], d[1], d[2], d[3]) for d in ad]:
        if [(d[0], d[1], d[2]) for d in wd] == [(d[0], d[1], d[2]) for d in ad]:
            return "another column at scalac's line"
        return "the order printed"
    if wd != ad:
        return "another message at scalac's place"
    if w["counts"] != a["counts"]:
        return "the count lines"
    if w["errors issued"] != a["errors issued"]:
        return "the errors issued"
    if w["exit"] != a["exit"]:
        return "the exit"
    return "typed again by one worker" if "typed again" in a else "other"


def pending_binding(record):
    return record


def validate_pending(expected, pending):
    """A listed line names a teq leg of a case, its oracle is recorded, and its reason is the one recomputed from its
    observation and the record (a line whose prose says another difference than the one it binds is refused)."""
    names = {c.name for c in cases()}
    for key, (row, kind, value) in pending.items():
        name, leg = key
        if name not in names or leg not in TEQ_LEGS or (name, "scalac") not in expected:
            raise ValueError(f"{key}: malformed listed line")
        want = reason(without_sources(expected[name, "scalac"]), (kind, value))
        if row != want:
            raise ValueError(f"{key}: the line says {row!r}, its observation says {want!r}")


def recorded(root, recording, expected, skipped):
    all_cases = cases()
    if recording:
        reference_controls(root)
    library = build_library(root) if any(c.library for c in all_cases) else None
    jobs = []
    with ThreadPoolExecutor(max_workers=int(os.environ.get("RC_JOBS", "4"))) as pool:
        for c in all_cases:
            lib = library if c.library else None
            for leg in ORACLE_LEGS:
                jobs.append((c, leg, pool.submit(observe_scalac, root, c, leg, lib) if recording else None))
            for leg in TEQ_LEGS:
                jobs.append((c, leg, pool.submit(observe_teq, root, c, leg, lib)))
        observed = {(c.name, leg): (f.result() if f else expected[c.name, leg]) for c, leg, f in jobs}
    if recording:
        for (name, leg), levels in RECORDER_CONTROL.items():
            got = [d[0] for d in json.loads(observed[name, leg][1])["diagnostics"]]
            if got != levels:
                raise ValueError(f"recorder control: {name} {leg} recorded {got}, a capture made another way shows {levels}")
        for c in all_cases:
            r = json.loads(observed[c.name, "scalac"][1])
            if c.claim == "diagnostics" and not r["diagnostics"] and not r["counts"]:
                raise ValueError(f"{c.name}: its claim expects diagnostics and scalac's record holds none")
        for line in mutation_controls({k: v for k, v in observed.items() if k[1] in ORACLE_LEGS}):
            print("reporter-contract record: " + line)
    for c in all_cases:
        for leg in ORACLE_LEGS:
            kept = json.loads(observed[c.name, leg][1]).get("sources")
            if kept != sources_digest(c, leg):
                raise ValueError(f"{c.name} {leg}: its sources or its invocation changed since scalac's record (record again)")
        oracle = without_sources(observed[c.name, "scalac"])
        for leg in ORACLE_LEGS:
            yield c.name, leg, observed[c.name, leg], observed[c.name, leg], ""
        for leg in TEQ_LEGS:
            actual = observed[c.name, leg]
            yield c.name, leg, oracle, actual, reason(oracle, actual)
    print(f"reporter-contract: typed again by one worker at eight workers (reported, not bound): {len(TYPED_AGAIN_SEEN)} of "
          f"{len(all_cases)} cases" + ("".join(f"\n  {n}: {why}" for n, why in sorted(TYPED_AGAIN_SEEN.items()))))


# ---- the mutation controls (README.md, "Mutation controls") -------------------------------------------------------

def mutant_sort(record, level):
    """A group's old sort kept: the diagnostics of one level re-sorted by place among their own positions."""
    r = json.loads(record)
    ds = r["diagnostics"]
    at = [i for i, d in enumerate(ds) if d[0] == level]
    for i, d in zip(at, sorted((ds[i] for i in at), key=lambda d: (d[1] or "", d[2], d[3]))):
        ds[i] = d
    return json.dumps(r, sort_keys=True)


def mutant_raw_counts(record, suppressed):
    """The right stream printed, raw records counted: the errors issued and the count lines taken from every error
    that arrived (the suppressed run's, hidden ones included), a diagnostic of no place no record."""
    r, s = json.loads(record), json.loads(suppressed)
    raw = sum(1 for d in s["diagnostics"] if d[0] == "error")
    r["errors issued"] = raw
    r["counts"] = [c for c in r["counts"] if "error" not in c] + ([f"{raw} error{'s' if raw != 1 else ''} found"] if raw else [])
    return json.dumps(r, sort_keys=True)


# Hiding applied to a sorted list rather than to the report order, stated by hand from the design reader's text
# (probe-ledger cases 29 and 40) until the oracle's events (raw spans, hidden diagnostics) make it mechanical: on case
# 29 the error sorted before the warning hides it and both infos; on case 40 the duplicate argument's span over both
# mismatches hides them.
MUTANT_HIDDEN_SORTED = {
    "29_macro_sequence": lambda r: {**r, "diagnostics": [d for d in r["diagnostics"] if d[0] == "error"],
                                    "counts": [c for c in r["counts"] if "error" in c]},
    "40_named_spans": lambda r: {**r, "diagnostics": r["diagnostics"][:1], "errors issued": 1, "counts": ["1 error found"]},
}
# The cells each mutant must turn red (the design reader's P2 6), and the cause each must give.
NAMED = {"one later group's old sort kept": (["21_phase_mix", "36_class_spans"], {"the order printed"}),
         "hiding applied to a sorted list": (["29_macro_sequence", "40_named_spans"], {"a diagnostic of scalac's not printed"}),
         "raw records counted": (["30_macro_duplicate", "18_summary_werror"], {"the count lines", "the errors issued"})}


def mutants_of(expected):
    """For each mutant, every case's mutated observation of scalac's own record."""
    out = {}
    for c in cases():
        plain = expected[c.name, "scalac"]
        sup = expected[c.name, "scalac-suppressed"]
        sorted_w = mutant_sort(mutant_sort(plain[1], "warning"), "error")
        out["one later group's old sort kept", c.name] = (plain[0], sorted_w)
        if c.name in MUTANT_HIDDEN_SORTED:
            r = MUTANT_HIDDEN_SORTED[c.name](json.loads(plain[1]))
            out["hiding applied to a sorted list", c.name] = (plain[0], json.dumps(r, sort_keys=True))
        else:
            out["hiding applied to a sorted list", c.name] = plain
        out["raw records counted", c.name] = (plain[0], mutant_raw_counts(plain[1], sup[1]))
    return out


def mutation_controls(expected, held=None):
    """scalac's own record, fed as an observation, is equal on every case; each mutant is red on its named cells for
    its named cause; the cases each mutant escapes are counted (they are equal under it). Returns the report lines."""
    lines = []
    expected = {k: (without_sources(v) if k[1] in ORACLE_LEGS else v) for k, v in expected.items()}
    for c in cases():
        if reason(expected[c.name, "scalac"], expected[c.name, "scalac"]) != "":
            raise ValueError(f"{c.name}: scalac's record is not equal to itself")
    mutated = mutants_of(expected)
    for label, (named, causes) in NAMED.items():
        red = [n for (l, n), obs in mutated.items() if l == label and obs != expected[n, "scalac"]]
        for n in named:
            if n not in red:
                raise ValueError(f"mutant {label!r}: {n} stays green")
            why = reason(expected[n, "scalac"], mutated[label, n])
            if why not in causes:
                raise ValueError(f"mutant {label!r}: {n} red for {why!r}, not {sorted(causes)}")
        escapes = len(cases()) - len(red)
        master = ""
        if held is not None:
            master = "; master's held line at one worker differs on " + ", ".join(
                n for n in named if (n, "teq-1") in held) if any((n, "teq-1") in held for n in named) else "; master equal on the named cells"
        lines.append(f"mutant {label!r}: red on {len(red)} cases (named {', '.join(named)} red for their cause), "
                     f"escaped by {escapes}{master}")
    return lines


def selftest(root):
    # The record's reading: a box, a bare unplaced line, the count lines.
    text = ("-- Warning: /x/Main.scala:1:38 ---\n1 |object Main {}\n  |      ^^^\n  |      first warning\n"
            "there was 1 feature warning; re-run with -feature for details\nNo warnings can be incurred under -Werror\n"
            "1 warning found\n1 error found\nCompilation failed\n")
    r = scalac_record(text, 1)
    assert [d[0] for d in r["diagnostics"]] == ["warning", "unplaced", "unplaced"], r
    assert r["counts"] == ["1 warning found", "1 error found"] and r["errors issued"] == 1, r
    rows = [json.dumps({"severity": "warning", "file": "/w/Main.scala", "line": 1, "col": 38, "message": "first warning"}),
            json.dumps({"severity": "outcome", "ok": False, "errors": 2})]
    t = teq_record("teq: typed again by one worker: a read of the history at item (1, 1): x\n2 errors found\n", 1, rows, 8)
    assert t["errors issued"] == 2 and t["typed again"] == "a read of the history at item (1, 1)" and t["counts"] == ["2 errors found"], t
    assert "typed again" not in teq_record("", 0, rows[:1], 1) and teq_record("", 0, rows[:1], 1)["errors issued"] == 0
    # A reporter that keeps the file and prints only the count line disagrees with its console; one that prints it agrees.
    muted = teq_record("1 warning found\n", 0, rows[:1], 1)
    spoken = teq_record("Main.scala:1:38: warning: first warning\n  x\n  ^\n1 warning found\n", 0, rows[:1], 1)
    assert not console_agrees(muted) and console_agrees(spoken), (muted, spoken)
    # The reasons, each from its own planted pair.
    base = {"diagnostics": [["error", "A.scala", 1, 2, ["x"]], ["error", "B.scala", 1, 2, ["y"]]],
            "counts": ["2 errors found"], "exit": 1, "errors issued": 2}
    w = ("ran", json.dumps(base, sort_keys=True))
    def as_obs(**change):
        return ("ran", json.dumps({**base, **change}, sort_keys=True))
    plants = {"the order printed": as_obs(diagnostics=base["diagnostics"][::-1]),
              "a diagnostic scalac does not print": as_obs(diagnostics=base["diagnostics"] + [["error", "C.scala", 1, 1, ["z"]]]),
              "a diagnostic of scalac's not printed": as_obs(diagnostics=base["diagnostics"][:1]),
              "another column at scalac's line": as_obs(diagnostics=[["error", "A.scala", 1, 3, ["x"]], base["diagnostics"][1]]),
              "another message at scalac's place": as_obs(diagnostics=[["error", "A.scala", 1, 2, ["w"]], base["diagnostics"][1]]),
              "the count lines": as_obs(counts=["2 errors found, more"]),
              "the errors issued": as_obs(**{"errors issued": 1}),
              "the exit": as_obs(exit=0),
              "typed again by one worker": ("ran", json.dumps({**base, "typed again": "x"}, sort_keys=True)),
              "timeout": ("timeout", "{}")}
    for want, obs in plants.items():
        got = reason(w, obs)
        assert got == want, (want, got)
    # A listed line whose prose is not its observation's difference is refused.
    names = [c.name for c in cases()]
    exp = {(names[0], "scalac"): w}
    validate_pending(exp, {(names[0], "teq-1"): ("the exit", *as_obs(exit=0))})
    try:
        validate_pending(exp, {(names[0], "teq-1"): ("the order printed", *as_obs(exit=0))})
    except ValueError:
        pass
    else:
        raise ValueError("selftest: a listed line's wrong prose was accepted")
    # The mutation controls, against the recorded scalac legs.
    from recorded_table import load
    if not (FIXTURES / "expected.tsv").exists():
        print("reporter-contract selftest: no record yet: the mutation controls wait for --record")
        return
    expected = load(FIXTURES / "expected.tsv", 2, ORACLE_HEADER)
    held = load(FIXTURES / "pending.txt", 3) if (FIXTURES / "pending.txt").exists() else {}
    for line in mutation_controls(expected, held):
        print("reporter-contract selftest: " + line)
    print(f"reporter-contract selftest: the record's reading, {len(plants)} planted reasons, a listed line's wrong prose "
          "refused; scalac's own record equal on every case")
