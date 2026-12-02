"""Capture scalac's side of the array table: each cell's fields and its program's stages.

A capture keeps each finished shape in its results directory and measures only the missing ones when it is run
again. --install FILE then writes a whole capture as a record. --check compares the capture, whole or the tenth,
with a record cell by cell (the suite's, or --against FILE).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
from tempfile import mkdtemp, NamedTemporaryFile
from time import monotonic

from check import AGAIN, FIELDS, HERE, VERSION, validate, verify_stages
from generate import generate, shapes
from matrix_records import exact_ids, parse, read_table, write_table
import named_cells
import normaliser_census
from observe import measure
import record_inputs
from run import sample
from transcript import payload


def atomic_table(path, header, rows):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    write_table(temporary, header, rows)
    temporary.replace(path)


def verify(key, row):
    verify_stages(row)
    validate(payload(row), oracle=True)


def capture(args, results):
    # Every process that measures a shard of this capture adds the inputs it read to one file, which the stamp reads.
    witness = record_inputs.Witness(HERE.parents[1]).start()
    observed = results / "inputs.json"
    matrix = {f"s{i:02d}": generate(shape) for i, shape in enumerate(shapes)}
    cells = {f"{sh}/{n}": c for sh, (_, part) in matrix.items() for n, c in part.items()}
    selected = sample(cells) | set(named_cells.lines(HERE).values()) if args.tenth else set(cells)
    library = Path(os.environ["SL"]).resolve(strict=True)
    work = results / "work"
    work.mkdir(exist_ok=True)
    # A finished shape belongs to this exact selection, library and recorder.
    signature = hashlib.sha256()
    support = HERE.parent / "support"
    for path in (Path(__file__), HERE / "observe.py", HERE / "transcript.py", support / "program_observation.py",
                 support / "recorded_stderr.py", library):
        signature.update(path.read_bytes())
    identity = VERSION | {"sample": "tenth" if args.tenth else "whole", "recorder": signature.hexdigest()}
    manifest = results / "capture.json"
    if manifest.exists():
        if parse(manifest.read_text()) != identity:
            raise ValueError(f"{results}: capture mode, recorder or library differs")
    else:
        with NamedTemporaryFile(mode="w", dir=results, delete=False) as stream:
            temporary = Path(stream.name)
            print(json.dumps(identity), file=stream)
        temporary.replace(manifest)
    start = monotonic()
    census = normaliser_census.Census()
    listed = normaliser_census.listed(HERE / "census.tsv", cells)
    fresh = {}

    def batch(sh):
        sources, part = matrix[sh]
        chosen = {n: c for n, c in part.items() if f"{sh}/{n}" in selected}
        ids = {f"{sh}/{n}" for n in chosen}
        shard = results / (sh + ".jsonl")
        if shard.exists():
            rows = read_table(shard, identity, ids, verify)
        else:
            directory = Path(mkdtemp(prefix=sh + "-", dir=work))
            measured = measure(directory, sources, chosen, True, None, library, {}, complete=True)
            rows = {f"{sh}/{n}": row for n, row in measured.items()}
            exact_ids(sh, ids, rows)
            # A shard is kept only once the census has read it.
            outside = sorted(set(census.outside_cells(rows)) - listed.keys())
            if outside:
                raise ValueError(f"census: scalac: {', '.join(outside)} hold a line of an engine's form outside an "
                                 "engine's trace")
            atomic_table(shard, identity, rows)
            witness.save(observed)
            fresh.update(rows)
        return rows

    rows = {}
    with census.installed(), ThreadPoolExecutor(args.jobs) as jobs:
        for future in as_completed([jobs.submit(batch, sh) for sh in matrix]):
            rows.update(future.result())
            print(f"array capture: {len(rows)}/{len(selected)} cells, {datetime.now().isoformat(timespec='seconds')}",
                  flush=True)
    exact_ids("capture", selected, rows)
    if fresh:
        problems, line = normaliser_census.judge(census, fresh, listed, "scalac")
        print(line)
        if problems:
            raise ValueError("; ".join(problems))
    else:
        print("census scalac: no shard measured in this capture")
    if args.check:
        saved = read_table(args.against or HERE / "scalac.jsonl", VERSION, cells, verify)
        moved = sorted(key for key in rows if payload(rows[key]) != payload(saved[key]))
        if moved:
            raise ValueError("scalac's recorded fields differ: " + ", ".join(moved))
        different = sorted(key for key in rows if rows[key] != saved[key])
        if different:
            raise ValueError("scalac's recorded stages differ: " + ", ".join(different))
    elif args.install:
        if not observed.is_file():
            raise ValueError(f"{results} holds no observation of its recording's inputs")
        witness.save(observed)
        count = record_inputs.stamp(json.loads(observed.read_text()), VERSION, "tests/array-classes/scalac.jsonl")
        atomic_table(args.install, VERSION, rows)
        print(f"array capture: the recording read {count} inputs of the tree, each digested")
    print(f"array capture: {len(rows)} of {len(selected)} cells, {monotonic() - start:.1f} s GREEN")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", required=True, action="store_true")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--whole", action="store_true")
    size.add_argument("--tenth", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--install", type=Path, metavar="FILE")
    parser.add_argument("--against", type=Path, metavar="FILE")
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if args.install and args.tenth:
        parser.error("--install writes a whole capture")
    if args.against and not args.check:
        parser.error("--against names the record --check compares with")
    if args.check:
        record_inputs.verify(args.against or HERE / "scalac.jsonl", VERSION, AGAIN)
    results = args.results.resolve()
    results.mkdir(parents=True, exist_ok=True)
    with (results / "capture.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        capture(args, results)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"FAIL array capture: {error}")
