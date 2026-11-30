"""Compare teq on four targets with the JVM and Scala.js records. TEQ names the binary and SL the scala-library jar."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from check import HERE, ROOT, TARGETS, cells_for, diagnostic, equal, observation, observed_kind, read_known, read_records, runtime, warning_option
from record import CLI, call, checked, sources
from selftest import selftest


def flags(options):
    result = []
    for opt in options:
        name, sep, value = opt.partition(":")
        if name not in ("-Werror", "-Wconf", "-Wtostring-interpolated", "-Wunused", "-language", "-deprecation", "-feature"):
            raise ValueError(f"no teq spelling for {opt}")
        result.append("-" + name.lower())
        if sep:
            result.append(value)
    return result


def library(row, spec, dest):
    dest.mkdir()
    files = [row / f for f in spec["files"]]
    if all(f.suffix == ".java" for f in files):
        checked(["javac", "-d", dest, *files])
    else:
        checked([*CLI, "--workspace", dest / "work", "-d", dest / "library.jar", *spec["options"], *files])
        return dest / "library.jar"
    return dest


class CellFailure(Exception):
    pass


def cell_process(cmd, row, phase):
    try:
        proc = call(cmd, cwd=row)
    except subprocess.TimeoutExpired as error:
        raise CellFailure(f"{phase} timed out after {error.timeout} s", "timeout") from error
    if not proc.returncode:
        return proc
    detail = []
    if proc.returncode < 0:
        detail.append(f"signal {-proc.returncode}")
    if phase != "run" and re.search(rb"^(?:a thread|thread '.*'(?: \(\d+\))?) panicked at ", proc.stderr, re.M):
        detail.append("panic")
    if (b"has overflowed its stack" in proc.stderr
            or re.search(rb'^Exception in thread "[^"]+" java\.lang\.StackOverflowError(?:[:\n]|$)'
                         rb'|^RangeError: Maximum call stack size exceeded\n\s+at ', proc.stderr, re.M)):
        detail.append("stack overflow")
    if detail:
        raise CellFailure(f"{phase}: {', '.join(detail)}", detail[0].removesuffix(f" {-proc.returncode}"))
    # The JVM backend exits 3 for a construct it cannot emit.
    if phase == "build" and proc.returncode not in (1, 3):
        raise ValueError(f"{cmd[0]} build exited {proc.returncode} without a compile verdict: {proc.stderr.decode()}")
    return proc


def measure(cell, spec, root, lib, binary, sl):
    key, target = cell.split("/")
    row = HERE / "rows" / key
    dest = root / key / target
    dest.mkdir(parents=True)
    opts = flags(spec["options"])
    diag = dest / "diagnostics"
    args = [*sources(row), *opts, "--diagnostics", diag]
    path = [str(sl)] if target in ("jvm", "js-sl") else []
    if lib:
        path.append(str(lib))
    if path:
        args += ["--classpath", os.pathsep.join(path)]
    if target == "interp":
        cmd = [binary, "interp", *args, "--main", spec["main"], "--", *spec["args"]]
    else:
        out = dest / ("classes" if target == "jvm" else "main.js")
        external_main = lib and (row / "lib" / (spec["main"] + ".java")).is_file()
        if target == "jvm":
            args += ["--target", "jvm"]
        args += ["--all-mains"] if target == "jvm" and external_main else ["--main", spec["main"]]
        if target == "js-sl":
            args.append("--std=scala-library")
        cmd = [binary, "compiler", "build", *args, "-o", out]
    proc = cell_process(cmd, row, "interp" if target == "interp" else "build")
    errors, warnings = [], []
    if diag.exists():
        for line in diag.read_text().splitlines():
            d = json.loads(line)
            if d["severity"] not in ("error", "warning", "migration warning"):
                continue
            message = d["message"].replace(str(row) + "/", "").split("\n")
            file = Path(d["file"]).name if d.get("file") else None
            item = diagnostic(None, file, d.get("line"), d.get("col"), message)
            if d["severity"] == "migration warning":
                item["severity"] = d["severity"]
            (errors if d["severity"] == "error" else warnings).append(item)
    warning_options = warning_option(spec["options"])
    observed = observation(proc.returncode, errors, warnings, warning_options)
    if target == "interp":
        if not errors and not (warnings and proc.returncode and warning_options):
            runtime(observed, proc)
            if b'Exception in thread "' in proc.stderr and observed["exception"] is None:
                raise ValueError(f"{cell}: uncaught exception has no class name\n{proc.stderr.decode()}")
            if proc.returncode and proc.stderr.strip() and observed["exception"] is None:
                observed["kind"] = "failed"
                observed["detail"] = proc.stderr.decode().strip()
            elif warning_options:
                observed["exit"] = 0
        return observed
    if proc.returncode:
        if not errors and not warnings:
            observed["kind"] = "failed"
            observed["detail"] = proc.stderr.decode().strip()
        return observed
    if target == "jvm":
        main = spec["main"] if external_main else "TeqMain"
        cmd = ["java", "-XX:-UsePerfData", "-cp", os.pathsep.join([str(out), *path]), main]
    else:
        cmd = ["node", out]
    run = cell_process([*cmd, *spec["args"]], row, "run")
    runtime(observed, run)
    if run.returncode and run.stderr.strip() and not observed["exception"]:
        raise ValueError(f"{cell}: run exited {run.returncode} without a class name\n{run.stderr.decode()}")
    if warning_options:
        observed["exit"] = proc.returncode
    return observed


def observe_cell(cell, spec, work, lib, binary, sl):
    start = monotonic()
    try:
        got = measure(cell, spec, work, lib, binary, sl)
    except CellFailure as error:
        got = {"kind": "failed", "detail": error.args[0], "cause": error.args[1]}
    return cell, got, monotonic() - start


def counts(cells, unequal, row_count, left, no_oracle):
    def tally(keys):
        listed = sum(k in unequal for k in keys)
        return {"cells": len(keys), "equal": len(keys) - listed, "listed": listed}
    return {"rows imported": row_count, "rows left out": left, "no oracle": no_oracle, **tally(cells),
            "by kind": {kind: tally([k for k, r in cells.items() if r["kind"] == kind])
                        for kind in ("refusal", "value", "warning")},
            "by target": {t: tally([k for k in cells if k.endswith("/" + t)]) for t in TARGETS}}


def observations(cells, specs, work):
    binary = os.environ.get("TEQ", str(ROOT / "target/release/teq"))
    if os.sep in binary:
        binary = str(Path(binary).resolve(strict=True))
    sl = Path(os.environ["SL"]).resolve(strict=True)
    libs = {}
    for key in sorted({c.split("/")[0] for c in cells}):
        if spec := specs[key]["library"]:
            libs[key] = library(HERE / "rows" / key, spec, work / (key + "-lib"))
    def one(cell):
        key = cell.split("/")[0]
        return observe_cell(cell, specs[key], work, libs.get(key), binary, sl)
    with ThreadPoolExecutor(max_workers=int(os.environ.get("JOBS", "4"))) as pool:
        yield from pool.map(one, cells)


def compare(suite, specs, sample, observe):
    start = monotonic()
    records = read_records(suite / "scalac.jsonl", specs)
    no_oracle = sum("unavailable" in record for record in records.values())
    cells = cells_for(records, specs)
    known = read_known(suite, cells)
    claim = json.loads((suite / "claim.json").read_text())
    left = claim["rows left out"]
    if type(left) != int or left < 0:
        raise ValueError("invalid count of rows left out")
    selected = cells
    if sample:
        groups = {}
        for k, r in cells.items():
            groups.setdefault((k.split("/")[1], r["kind"], k in known), k)
        selected = {k: cells[k] for k in sorted(groups.values())}
    unequal = set()
    problems = []
    seen = set()
    slowest = None
    for k, got, seconds in observe(selected):
        if k in seen or k not in selected:
            raise ValueError(f"unexpected observation {k}")
        seen.add(k)
        if equal(selected[k], got):
            if slowest is None or seconds > slowest[0]:
                slowest = seconds, k
            if k in known:
                problems.append(f"{k} is equal and still listed")
        else:
            unequal.add(k)
            if k not in known:
                problems.append(f"{k} is unequal and unlisted\nscalac {json.dumps(selected[k])}\nteq    {json.dumps(got)}")
            elif observed_kind(got) != known[k]:
                problems.append(f"{k} is listed as {known[k]}, observed {observed_kind(got)}: {json.dumps(got)[:400]}")
    if seen != selected.keys():
        raise ValueError(f"missing observations: {sorted(selected.keys() - seen)}")
    if not sample and counts(cells, unequal, len(specs), left, no_oracle) != claim:
        problems.append("claim.json differs from measured counts")
    for problem in problems:
        print("FAIL " + problem)
    if slowest:
        print(f"slowest equal cell: {slowest[1]}, {slowest[0]:.3f} s")
    print(f"scalac-rows: {len(selected)} cells, {len(selected) - len(unequal)} equal, "
          f"{len(known & selected.keys())} listed, {monotonic() - start:.1f} s {'RED' if problems else 'GREEN'}")
    return int(bool(problems))


def run(suite, specs, sample, observe):
    try:
        return compare(suite, specs, sample, observe)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(f"FAIL scalac-rows: {error}")
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true")
    mode.add_argument("--whole", action="store_true")
    args = parser.parse_args()
    try:
        selftest(run, observe_cell)
    except ValueError as error:
        print(f"FAIL scalac-rows: {error}")
        return 1
    specs = {p.name: json.loads((p / "row.json").read_text()) for p in sorted((HERE / "rows").iterdir())}
    with TemporaryDirectory(dir=ROOT / "out") as tmp:
        return run(HERE, specs, args.sample, lambda cells: observations(cells, specs, Path(tmp)))


if __name__ == "__main__":
    sys.exit(main())
