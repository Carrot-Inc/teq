"""Run every member cell and hold the result to scalac and the pending list."""
import argparse
from collections import Counter
import concurrent.futures
import hashlib
import json
from itertools import zip_longest
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from corpus import ADAPTATION, CELL_SECONDS, EXPECTED, HEADER, ROOT, cases, legs, sources

sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import comparable, difference as diagnostic_difference, scala_library
sys.path.insert(0, str(ROOT / "tests/support"))
import pending


def valid_diagnostic(diagnostic):
    if not isinstance(diagnostic, list) or len(diagnostic) != 5:
        return False
    severity, file, line, column, message = diagnostic
    if file is not None and not (isinstance(file, str) and file):
        return False
    if not all(type(n) is int and (n > 0 if file else n == 0) for n in (line, column)):
        return False
    return (severity in ("error", "warning", "migration warning", "info") and
            isinstance(message, list) and bool(message) and all(isinstance(s, str) for s in message))


def read_records(path, inventory):
    records = {}
    lines = path.read_text().splitlines()
    if not lines or lines[0] != HEADER:
        raise ValueError(f"malformed record header on line 1: expected {HEADER!r}")
    for i, line in enumerate(lines[1:], 2):
        if line.startswith("#"):
            raise ValueError(f"malformed record on line {i}")
        fields = line.split("\t")
        if len(fields) != 5:
            raise ValueError(f"malformed record on line {i}")
        case, leg, status, diagnostic_text, output_text = fields
        key = f"{case}/{leg}"
        if key not in inventory:
            raise ValueError(f"unknown cell {key}")
        if key in records:
            raise ValueError(f"duplicated record {key}")
        # Every cell of this corpus has scalac's answer: a cell without one would judge nothing it observed.
        if status in ("harness timeout", "process failed", "no oracle"):
            raise ValueError(f"{status} in record {key}")
        diags, output = json.loads(diagnostic_text), json.loads(output_text)
        if not (isinstance(diags, list) and all(map(valid_diagnostic, diags)) and isinstance(output, str)):
            raise ValueError(f"malformed record {key}")
        if (status not in ("accept", "refuse") or
              (status == "refuse") != any(d[0] == "error" for d in diags) or
              ((leg == "check" or status == "refuse") and output)):
            raise ValueError(f"malformed record {key}")
        records[key] = status, diags, output
    missing = inventory - records.keys()
    if missing:
        raise ValueError(f"missing record {min(missing)}")
    return records


def messages(diags):
    return [r for d in diags if d[0] != "info" and (r := comparable(*d))]


def difference(want, got):
    status, diags, output = got
    if status not in ("accept", "refuse"):
        return status
    reference, actual = messages(want[1]), messages(diags)
    if status != want[0]:
        kind = "wrong acceptance" if status == "accept" else "wrong refusal"
    else:
        kind = "wrong refusal" if status == "refuse" else "wrong value"
    for i, (w, g) in enumerate(zip_longest(reference, actual)):
        if not w or not g or w[0] != g[0]:
            return kind + ": " + diagnostic_difference(i, len(reference), w, g)
    if status != want[0]:
        return kind
    if output != want[2]:
        return f"wrong value: expected {want[2]!r}, got {output!r}"


def execute(cmd, work, until, diagnostic_file=None, env=None):
    try:
        proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, errors="replace",
                              timeout=max(0, until - time.monotonic()), env=env)
    except FileNotFoundError:
        if diagnostic_file:
            return "missing executable", [], ""
        raise
    except subprocess.TimeoutExpired:
        return "timed out", [], ""
    if proc.returncode and "panicked at" in proc.stderr:
        return "panic", [], ""
    if proc.returncode < 0:
        return f"signal {signal.Signals(-proc.returncode).name}", [], ""
    diags = []
    if diagnostic_file:
        # A missing or broken diagnostics stream cannot prove a refusal.
        if proc.returncode == 1 and not diagnostic_file.is_file():
            return "compiler exited 1 without a diagnostic", [], ""
        records = [json.loads(line) for line in diagnostic_file.read_text().splitlines()]
        for d in records:
            if d["severity"] in ("outcome", "info"):
                continue
            diags.append((d["severity"], Path(d["file"]).name if d.get("file") else None,
                          d.get("line") or 0, d.get("col") or 0, d["message"].splitlines()))
        if any(d[0] == "error" for d in diags):
            if proc.returncode != 1:
                return f"inconsistent diagnostic exit {proc.returncode}", diags, ""
            return "refuse", diags, ""
        if proc.returncode and cmd[1] != "interp":
            return f"compiler exited {proc.returncode} without a diagnostic", diags, ""
    if proc.returncode:
        return f"wrong value: runtime exit {proc.returncode}", diags, ""
    return "accept", diags, proc.stdout


WORKER_CASES = ("completion_min", "completion_warm")


def compile_cell(cmd, work, deadline, diag, threads=None):
    env = None
    if threads is not None:
        cmd += ["--threads", str(threads)]
        env = {**os.environ, "TEQ_TYPER_THRESHOLD": "0"}
    return execute(cmd, work, deadline, diag, env)


def measure_workers(binary, work):
    """Twelve eight-thread trials of each completion control: their answers, judged with the cells."""
    trials = {}
    for name in WORKER_CASES:
        trials[name] = []
        for i in range(12):
            trial = work / f"{name}-8-{i}"
            trial.mkdir()
            diag = trial / "check.jsonl"
            cmd = [binary, "compiler", "check", *sources(ADAPTATION / name)[1],
                   "--no-cache", "--diagnostics", diag]
            trials[name].append(compile_cell(cmd, trial, time.monotonic() + CELL_SECONDS, diag, 8))
    return trials


def note_of(want, why):
    """A difference as a list line keeps it: its first line and scalac's record, by digest."""
    digest = hashlib.sha256(json.dumps(want, separators=(",", ":")).encode()).hexdigest()[:8]
    return f"{pending.clean(why.splitlines()[0])} [scalac {digest}]"


def judge_workers(trials, records, listed):
    """Every trial of the cold and the warm control held to its oracle as its cell is: scalac's answer, or the
    difference its one-worker cell is listed with. How often each comes is printed, a diagnostic only."""
    right = True
    for name in WORKER_CASES:
        key, answers = f"{name}/check", trials[name]
        counts = Counter(answer[0] for answer in answers)
        notes = [note_of(records[key], why) if (why := difference(records[key], answer)) else None
                 for answer in answers]
        as_listed = sum(note is not None and note == listed.get(key) for note in notes)
        print(f"members: {name} --threads 8: {counts['accept']} accepted, {counts['refuse']} refused "
              f"({notes.count(None)} as scalac, {as_listed} as listed)")
        if wrong := [note for note in notes if note is not None and note != listed.get(key)]:
            print(f"members: {name} --threads 8: {wrong[0]} ({len(wrong)} of {len(answers)} trials neither "
                  f"scalac's answer nor the listed one)")
            right = False
    return right


def observe(case, work, binary, jar):
    work.mkdir()
    library, client = sources(case)
    products = work / "products"
    lib_answer = ("accept", [], "")
    lib_seconds = 0
    if library:
        start = time.monotonic()
        diag = work / "library.jsonl"
        lib_answer = execute([binary, "compiler", "build", *library, "--target", "jvm",
                              "--products", products, "--classpath", jar, "--no-cache",
                              "--diagnostics", diag], work, start + CELL_SECONDS, diag)
        lib_seconds = time.monotonic() - start
    out = {}
    for leg in legs(case):
        start = time.monotonic()
        deadline = start + CELL_SECONDS - lib_seconds
        answer = lib_answer
        if lib_answer[0] == "accept":
            cp = ([str(products)] if library else []) + ([jar] if leg in ("js-library", "jvm") else [])
            diag = work / (leg + ".jsonl")
            options = ["--no-cache", "--diagnostics", diag]
            if cp:
                options += ["--classpath", os.pathsep.join(cp)]
            if leg == "check":
                command = ["compiler", "check"]
            elif leg == "interp":
                command = ["interp"]
            else:
                target = "jvm" if leg == "jvm" else "js"
                dest = work / ("classes" if target == "jvm" else leg + ".js")
                command = ["compiler", "build", "--target", target, "-o", dest]
                if target == "js":
                    options += ["--std=scala-library" if leg == "js-library" else "--std=lean"]
            threads = 1 if case.name in WORKER_CASES and leg == "check" else None
            status, diags, output = compile_cell([binary, *command, *client, *options],
                                                 work, deadline, diag, threads)
            if status == "accept" and leg not in ("check", "interp"):
                if not dest.exists():
                    raise ValueError(f"build did not produce {dest.name}")
                run = (["java", "-Xverify:all", "-cp", os.pathsep.join([str(dest), *cp]), "TeqMain"]
                       if leg == "jvm" else ["node", dest])
                status, _, output = execute(run, work, deadline)
            answer = status, lib_answer[1] + diags, "" if leg == "check" else output
        out[f"{case.name}/{leg}"] = answer, lib_seconds + time.monotonic() - start
    return out


def collect(inventory, keys, tmp):
    binary = Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve()
    jar = scala_library()
    for command in ("node", "java"):
        if shutil.which(command) is None:
            raise ValueError(f"missing executable {command}")
    results = {}
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("MEMBERS_JOBS", 4))) as pool:
        futures = {case: pool.submit(observe, case, Path(tmp) / case.name, binary, jar)
                   for case in inventory}
        for case, future in futures.items():
            try:
                results.update(future.result())
            except Exception as e:
                raise ValueError(f"{case.name}: harness failed: {e}") from e
    if results.keys() != keys:
        raise ValueError("incomplete harness run")
    return results, measure_workers(binary, Path(tmp))


def suite(path, flags, relist, keep=None, observation=None):
    """Judge a run against the oracle at `path`. `keep` writes what the run observed; `observation` judges such a
    file instead of running a compiler (the self-test's planted oracles, judged against one collection)."""
    start = time.monotonic()
    if not observation:
        tables = subprocess.run([sys.executable, ROOT / "tests/members/adaptation/check_tables.py"], timeout=60)
        if tables.returncode:
            return tables.returncode
    inventory = cases()
    keys = {f"{c.name}/{leg}" for c in inventory for leg in legs(c)}
    records = read_records(path, keys)
    scratch = ROOT / "out/members"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        if observation:
            if not observation.is_file():
                raise ValueError(f"no kept observation at {observation}: the run that keeps one did not end")
            kept = json.loads(observation.read_text())
            results = {key: (tuple(answer), seconds) for key, (answer, seconds) in kept["cells"].items()}
            trials = {name: [tuple(answer) for answer in answers] for name, answers in kept["workers"].items()}
            if results.keys() != keys or trials.keys() != set(WORKER_CASES):
                raise ValueError(f"observation {observation} is not of this corpus")
        else:
            results, trials = collect(inventory, keys, tmp)
            if keep:
                keep.write_text(json.dumps({"cells": results, "workers": trials}))
        refused = sum(records[f"{c.name}/check"][0] == "refuse" for c in inventory)
        passed = []
        listed = pending.read("members")
        measured = judge_workers(trials, records, listed)
        changed = {}
        failing = set()
        with (Path(tmp) / "results").open("w") as f:
            for key, (answer, seconds) in sorted(results.items()):
                want = records[key]
                if why := difference(want, answer):
                    note = note_of(want, why)
                    print(f"fail {key}\t{note}", file=f)
                    failing.add(key)
                    if key in listed and listed[key] != note:
                        changed[key] = note
                else:
                    print(f"pass {key}", file=f)
                    passed.append((seconds, key))
        print(f"members: {len(inventory)} cases, {len(keys)} cells, every one with scalac's answer")
        print(f"no SemanticDB oracle: scalac refuses {refused} cases")
        if passed:
            seconds, key = max(passed)
            print(f"members: bound {CELL_SECONDS}s per cell, slowest right {key} {seconds:.2f}s")
        print(f"members: whole run {time.monotonic()-start:.1f}s")
        if missing := relist - (listed.keys() & failing):
            raise ValueError(f"cannot re-list a cell without a listed difference: {min(missing)}")
        if measured and (replacements := relist & changed.keys()):
            for key in sorted(replacements):
                listed[key] = changed[key]
            pending.write("members", listed)
            for key in sorted(replacements):
                print(f"re-listed {key}\t{listed[key]}")
        if stale := changed.keys() - relist:
            for key in sorted(stale):
                print(f"listed: {key}\t{listed[key]}\nactual: {key}\t{changed[key]}")
            return 1
        if not measured:
            return 1
        return pending.main(["members", str(Path(tmp) / "results"), *flags])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("add", "update", "self-test"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--records", type=Path, default=EXPECTED, help="judge an alternate oracle")
    parser.add_argument("--relist", nargs="+", default=[], metavar="CASE/LEG",
                        help="replace the named pending entries with their current differences")
    parser.add_argument("--keep-observation", type=Path, metavar="FILE", help="write what the run observed")
    parser.add_argument("--observation", type=Path, metavar="FILE",
                        help="judge an alternate oracle against a kept observation, running no compiler")
    args = parser.parse_args()
    if args.relist and (args.self_test or args.add or args.update):
        parser.error("--relist requires a plain suite run")
    if args.records != EXPECTED and (args.add or args.update or args.relist):
        parser.error("only the suite oracle can update the lists")
    if args.observation and (args.records == EXPECTED or args.keep_observation):
        parser.error("--observation judges an alternate oracle (--records) only")
    if args.self_test:
        from self_test import self_test
        return self_test()
    return suite(args.records, [f for f in ("--add", "--update") if getattr(args, f[2:])], set(args.relist),
                 args.keep_observation, args.observation)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(f"members: {error}")
