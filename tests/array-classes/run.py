"""The JVM array-class matrix. --whole (default) builds every program. --tenth builds
every tenth program of each maker/family set (the concrete Java overloads are distinct).
run.sh --oracle captures scalac 3.8.4 (capture.py). --list FILE writes the list of
differences, each with both observation digests, to FILE from a whole teq measurement.
--results DIR keeps the shards; --check reads them. --measure FIRST:END writes just those
numbered shapes into DIR, for a subsequent complete --check. TEQ names the compiler and SL
the library.

Each known.tsv line names one cell, its kind, the row title for an independent difference,
scalac's code and record digest, the digests of scalac's observation and of this compiler's,
and just the fields in which its record departs from scalac.
The class= instrumentation is compared separately from program output. A descriptor is read on every marked method.

--claim FILE additionally checks the whole run's numerical fences against a JSON object
(see claim.json). It may also name the printed counts of corrections.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from time import monotonic

from check import (AGAIN, FIELDS, HERE, KINDS, VERSION, baseline_counts, check_cell, delta, exact_ids, kind, parse,
                   read_known, oracle_code, read_oracle, read_shard, write_list)
from generate import generate, shapes
import named_cells
import option_probe
import normaliser_census
from observe import LIMITS, SLOWEST, SCALA, checked, measure
import record_inputs
from selftest import checked_selftest as selftest
from transcript import digest


BASE = ("wrong allocation classes", "consumer-only at marked use", "class-value controls", "equal at marked use",
        "jointly successful")
FENCES = (*BASE, "newly unequal at marked use", "newly failing")
CHANGES = ("newly unequal", "corrected allocation classes", "marked-use consumers fully equal",
           "class-value controls equal", "became equal")


def sample(cells):
    sets = defaultdict(list)
    for key, cell in cells.items():
        shard, entry = key.split("/")
        shape = shapes[int(shard[1:])]
        family = shape.typ if shape.family == "java" else shape.family
        sets[cell.maker, family].append((entry, shard, key))
    return {key for rows in sets.values() for _, _, key in sorted(rows)[::10]}


def collect(args, results, matrix, selected, cell_times):
    results.mkdir(exist_ok=True, parents=True)
    identity = results / "run.json"
    mode = {"record": VERSION, "sample": "tenth" if args.tenth else "whole", "oracle": args.oracle}
    if getattr(args, "bound", False):
        mode["observation"] = 1
    if args.check:
        header = parse(identity.read_text())
        if not header.get("binary") or header != mode | {"binary": header["binary"]}:
            raise ValueError(f"{identity}: run mode or version differs")
        return header

    binary = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
    if os.sep in binary:
        binary = str(Path(binary).resolve())
    library = Path(os.environ["SL"]).resolve()
    if not library.is_file():
        raise ValueError(f"missing scala-library jar {library}")
    header = mode | {"binary": "scalac " + SCALA if args.oracle else checked([binary, "--version"]).strip()}
    if identity.exists():
        if not args.measure or parse(identity.read_text()) != header:
            raise ValueError(f"{results}: already holds a run")
    else:
        identity.write_text(json.dumps(header) + "\n")
    lo, end = map(int, args.measure.split(":")) if args.measure else (0, len(matrix))
    if not 0 <= lo < end <= len(matrix):
        raise ValueError("invalid shape interval")
    work = results / "work"
    work.mkdir(exist_ok=True)
    for sh in list(matrix)[lo:end]:
        shard = results / (sh + ".json")
        if shard.exists():
            raise ValueError(f"{shard}: already measured")
        build = Path(mkdtemp(prefix=sh + "-", dir=work))
        sources, part = matrix[sh]
        chosen = {n: c for n, c in part.items() if f"{sh}/{n}" in selected}
        elapsed = {}
        rows = measure(build, sources, chosen, args.oracle, binary, library, elapsed, complete="observation" in mode)
        cell_times.update({f"{sh}/{n}": t for n, t in elapsed.items()})
        record = build / "record.json"
        record.write_text(json.dumps(header) + "\n" + json.dumps(rows))
        record.rename(shard)
        print(f"{sh}: {len(rows)} cells measured", flush=True)
    if args.measure:
        print(f"array-classes: measured shapes [{lo}, {end}); --check requires all {len(matrix)}")
    return header


# The shape the whole form observes again in two halves: the matrix's first, by the generator's order.
CHECKED_SHAPE = "s00"


def depends_on_batch(root, shape, sources, part, rows, observe):
    """The cells of `shape` whose observation (`rows`, by entry) is not the one each has when the shape's batch is
    built as two halves; `observe(directory, sources, cells)` measures a half."""
    entries = list(part.items())
    middle = len(entries) // 2
    again = {}
    for i, half in enumerate((entries[:middle], entries[middle:])):
        if not half:
            continue
        directory = root / f"{shape}-half-{i}"
        directory.mkdir(parents=True)
        again |= observe(directory, sources, dict(half))
    return sorted(f"{shape}/{n}" for n in part if again[n] != rows[n])


def batch_issue(key):
    return f"array-classes: {key}: its observation depends on its batch"


def bounds(slowest_right):
    print(f"bounds: {LIMITS['build']} s a build, {LIMITS['cell']} s a cell; "
          f"slowest build {SLOWEST['build']:.1f} s, slowest cell {SLOWEST['cell']:.1f} s, "
          f"slowest right cell JVM {slowest_right:.3f} s")


def compare(args, results, suite, matrix, check_runner=False, tables=None):
    """`tables`: the directory of named.tsv, which the suite's own runs read closed."""
    cells = {f"{sh}/{n}": c for sh, (_, part) in matrix.items() for n, c in part.items()}
    if not cells:
        raise ValueError("empty generated set")
    selected = sample(cells) | set(named_cells.lines(tables).values() if tables else ()) if args.tenth else set(cells)
    if not selected:
        raise ValueError("empty selected set")
    if check_runner:
        option_probe.SAMPLE = args.tenth
        selftest(run, args.tenth)
    SLOWEST.update(build=0.0, cell=0.0)
    start = monotonic()
    cell_times = {}
    if args.measure:
        header = collect(args, results, matrix, selected, cell_times)
        oracle = None if args.oracle else read_oracle(suite / "scalac.jsonl", cells)
        lo, end = map(int, args.measure.split(":"))
        right = []
        for sh in list(matrix)[lo:end]:
            keys = {n for n in matrix[sh][1] if f"{sh}/{n}" in selected}
            for n, row in read_shard(results / (sh + ".json"), keys, header).items():
                key = f"{sh}/{n}"
                if key in cell_times and (oracle is None or not delta(oracle[key], row)):
                    right.append(cell_times[key])
        bounds(max(right, default=0))
        return 0
    # A run of the suite binds each listed line to both observations; a self-test's scratch table has no stages.
    bound = getattr(args, "bound", False)
    listing = getattr(args, "list", None)
    scalac_digests = {} if bound else None
    listed_digests = {}
    oracle = read_oracle(suite / "scalac.jsonl", cells, scalac_digests)
    named = named_cells.read(tables, cells, oracle) if tables else {}
    known = {} if args.oracle or listing else read_known(suite / "known.tsv", cells, oracle, scalac_digests,
                                                         listed_digests)
    baseline = {k: known.get(k, ("equal", row)) for k, row in oracle.items()}
    full = baseline_counts(cells, oracle, baseline)
    if not args.oracle:
        print("baseline fences: " + ", ".join(f"{k} {full[k]}" for k in BASE)
              + ", permitted newly unequal 0, permitted newly failing 0", flush=True)
        print("including enclosing descriptors: " + ", ".join(f"{full[k]} {k}" for k in ("equal", *KINDS)), flush=True)
    if args.tenth:
        exact_ids("sample shards", matrix, {k.split("/")[0] for k in selected})
        for field in ("maker", "shape"):
            exact_ids(f"sample {field}s", {getattr(c, field) for c in cells.values()},
                      {getattr(cells[k], field) for k in selected})
        exact_ids("sample kinds", {v[0] for v in known.values()} & set(KINDS),
                  {known[k][0] for k in selected & known.keys()} & set(KINDS))

    census = normaliser_census.Census() if getattr(args, "census", False) and not args.check else None
    with census.installed() if census else nullcontext():
        header = collect(args, results, matrix, selected, cell_times)

    problems = []
    streams = {}
    counts = Counter()
    fields = {field: Counter() for field in FIELDS}
    measured = {}
    matches = 0
    slowest_right = 0.0
    for sh, (_, part) in matrix.items():
        keys = {n for n in part if f"{sh}/{n}" in selected}
        rows = read_shard(results / (sh + ".json"), keys, header)
        for n in sorted(keys):
            key = f"{sh}/{n}"
            _, base = baseline[key]
            actual = rows[n]
            streams[key] = actual
            reference = oracle[key]
            if listing:
                measured[key] = actual
                continue
            if key in listed_digests:
                sha = digest(actual)
                if sha != listed_digests[key]:
                    problems.append(f"{key}: stale teq observation: expected {listed_digests[key]}, observed {sha}")
            changes = delta(reference, actual) if not args.oracle else {
                k: actual[k] for k in FIELDS if reference[k] != actual[k]}
            matches += not changes
            if not changes:
                slowest_right = max(slowest_right, cell_times.get(key, 0.0))
            expected = reference if args.oracle else base
            unexpected = changes if args.oracle else delta(expected, actual)
            for field in FIELDS:
                if field in unexpected:
                    fields[field]["unexpected"] += 1
                elif field in changes:
                    fields[field]["known"] += 1
                else:
                    fields[field]["equal"] += 1
            if args.oracle:
                for field, observed in changes.items():
                    problems.append(f"{key} oracle {field}: expected {reference[field]!r}, observed {observed!r} "
                                    f"(scalac code {oracle_code(reference) or '-'})")
            else:
                problems.extend(f"{p} (scalac code {oracle_code(reference) or '-'})"
                                for p in check_cell(key, cells[key], reference, base, actual, counts))
    exact_ids("shards", set(matrix), {p.stem for p in results.glob("s*.json")})
    halves = None
    # The suite's whole run judging this compiler (not a plant's judge) observes one shape's batch again in two halves.
    if check_runner and not (args.oracle or args.tenth or args.check or args.measure or listing):
        begun = monotonic()
        sources, part = matrix[CHECKED_SHAPE]
        shard = read_shard(results / (CHECKED_SHAPE + ".json"), set(part), header)
        binary = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
        binary = str(Path(binary).resolve()) if os.sep in binary else binary
        library = Path(os.environ["SL"]).resolve()
        depends = depends_on_batch(results / "halves", CHECKED_SHAPE, sources, part, shard,
                                   lambda directory, sources, cells: measure(directory, sources, cells, False, binary,
                                                                             library, {}, complete=True))
        problems += [batch_issue(key) for key in depends]
        halves = (len(part), len(depends), monotonic() - begun)
        print(f"batch check: {halves[0]} cells of {CHECKED_SHAPE} observed again in two halves, {halves[1]} depend on "
              f"their batch, {halves[2]:.1f} s", flush=True)
    if census:
        found, line = normaliser_census.judge(census, streams, normaliser_census.listed(suite / "census.tsv", cells),
                                              "scalac" if args.oracle else "teq")
        print(line)
        problems += found
    if listing:
        if problems:
            for problem in problems:
                print("FAIL " + problem)
            return 1
        listed = write_list(listing, cells, oracle, scalac_digests, measured)
        print(f"array listing: {len(measured)} measured cells, {listed} listed")
        return 0
    for field, tally in fields.items():
        print(f"{field}: {tally['equal']} equal, {tally['known']} known, {tally['unexpected']} unexpected")
    if not args.oracle:
        print("observed transitions: " + ", ".join(f"{k} {counts[k]}" for k in (*FENCES[-2:], *CHANGES)))
    if args.claim:
        counts.update(full)
        claim = parse(args.claim.read_text())
        exact_ids("claim", FENCES, set(claim) - set(CHANGES) - {"consumer", "equal"})
        for key, expected in claim.items():
            if type(expected) != int or expected != counts[key]:
                problems.append(f"claim {key}: expected {expected!r}, observed {counts[key]}")
    for p in problems:
        print("FAIL " + p)
    verdict = "RED" if problems else "GREEN"
    if args.oracle:
        result = f"scalac {SCALA}, {matches} of {len(selected)} cells match the record"
    else:
        result = (f"{len(selected)} cells, {matches} equal, {len(known.keys() & selected)} listed; "
                  f"{counts['newly unequal at marked use']} newly unequal at marked use, {counts['newly failing']} newly failing, "
                  f"{counts['became equal']} became equal and still listed")
    if not args.check:
        bounds(slowest_right)
    if named and not args.oracle:
        equal = sorted(f"{name} {cell}" for name, cell in named.items() if cell in selected and cell not in known)
        print(f"named cells {len(set(named.values()) & selected)} of {len(named)}: as scalac today {len(equal)}"
              + (f" ({', '.join(equal)})" if equal else ""))
    if halves:
        result += f"; {halves[0]} cells observed again in two halves"
    print(f"array-classes: {result}; {monotonic() - start:.1f} s {verdict}")
    return int(bool(problems))


def run(args, results, suite, matrix, check_runner=False, tables=None):
    try:
        return compare(args, results, suite, matrix, check_runner, tables)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(f"FAIL array-classes: {error}")
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--whole", action="store_true")
    size.add_argument("--tenth", action="store_true")
    parser.add_argument("--oracle", action="store_true")
    parser.add_argument("--claim", type=Path)
    parser.add_argument("--results", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--measure", metavar="FIRST:END")
    parser.add_argument("--list", type=Path, metavar="FILE",
                        help="write the list of differences, each with both observation digests, to FILE")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--timings", action="store_true", help="print the seconds of each plant of the self-test")
    parser.add_argument("--verify-record", action="store_true",
                        help="verify that scalac.jsonl's header digests the inputs as they are, and end")
    args = parser.parse_args()
    import plant_counts
    plant_counts.TIMINGS = args.timings
    if args.verify_record and (args.list or args.check or args.measure or args.oracle or args.self_test):
        parser.error("--verify-record runs alone")
    # Every run of this driver judges with scalac's record, or with what it binds; capture.py writes it.
    try:
        count = record_inputs.verify(HERE / "scalac.jsonl", VERSION, AGAIN)
    except (ValueError, OSError) as error:
        print(f"FAIL array-classes: {error}")
        return 1
    if args.verify_record:
        print(f"array-classes: tests/array-classes/scalac.jsonl is bound to its {count} inputs")
        return 0
    args.bound = not args.oracle
    args.census = True
    if args.list and (args.tenth or args.check or args.measure or args.oracle or args.claim or args.self_test):
        parser.error("--list requires a whole teq measurement")
    if (args.check or args.measure) and not args.results:
        parser.error("--check and --measure need --results")
    if args.claim and (args.tenth or args.measure or args.oracle):
        parser.error("--claim requires a whole teq comparison")
    if args.self_test:
        option_probe.SAMPLE = args.tenth
        selftest(run, args.tenth)
        return 0
    matrix = {f"s{i:02d}": generate(shape) for i, shape in enumerate(shapes)}
    if args.results:
        return run(args, args.results.resolve(), HERE, matrix, check_runner=True, tables=HERE)
    with TemporaryDirectory(prefix="teq-array-classes.") as work:
        return run(args, Path(work).resolve(), HERE, matrix, check_runner=True, tables=HERE)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        sys.exit(f"FAIL array-classes: {error}")
