import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from cells import HERE, TESTS, inventory
from identities import fence, identities, read, twin_fence, write
from judge import judge, save, table, validate
from plants import self_test
from runner import Failure, Run, client_build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true", help="record scalac clients and both compilers' bindings")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--only", metavar="REGEX", help="select cells by producer/kind")
    selection.add_argument("--sample", action="store_true", help="one leg per grid pair and hand-written kind")
    args = parser.parse_args()
    if args.record and args.sample:
        parser.error("record complete cells")
    start = time.monotonic()
    cells = inventory()
    all_keys = {f"{name}/{leg}" for name, cell in cells.items() for leg in cell.legs}
    selected = {}
    for name, cell in cells.items():
        if args.only and not re.search(args.only, name):
            continue
        if args.sample:
            if cell.kind.endswith("_scala2") and f"3.8.4/{cell.kind.removesuffix('_scala2')}" in cells:
                continue
            legs = ("jvm" if "jvm" in cell.legs else "interp-source",)
            # One product leg: the twins at eight workers, the producer and client the worker plants build.
            selected[name] = legs + ("product-8",) if cell.kind == "twins" else legs
        else:
            selected[name] = cell.legs
    if not selected:
        raise Failure("empty selection")
    keys = {f"{name}/{leg}" for name, legs in selected.items() for leg in legs}
    binary = Path(os.environ.get("TEQ", TESTS.parent / "target/release/teq")).resolve(strict=True)
    oracle_path = HERE / "scalac.jsonl"
    identity_path = HERE / "identities.tsv"
    previous = read(identity_path, all_keys, partial=args.record) if identity_path.exists() or not args.record else {}
    if args.record and args.only and not previous:
        raise Failure("first identity recording requires the full inventory")
    if not args.record:
        oracle = table(oracle_path, all_keys)
        for row in oracle.values():
            validate(row)
        listed = table(HERE / "differences.jsonl", all_keys, partial=True)
        for key, entry in listed.items():
            judge(key, oracle[key], entry["observed"], entry)

    scratch = TESTS.parent / "out" / "super-accessors"
    scratch.mkdir(parents=True, exist_ok=True)
    failures = []
    records = {}
    bindings = {}
    actual = {}
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        def observe(name):
            cell = cells[name]
            work = Path(tmp) / name
            cell.sources(work)
            run = Run(work, cell, binary)
            results = []
            for leg in selected[name]:
                key = f"{name}/{leg}"
                want = run.oracle(leg)
                got = run.actual(leg)
                validate(want)
                validate(got)
                run.actual(client_build(leg))
                if "product" in leg:
                    run.actual("interp-source" if leg.startswith("interp") else "whole")
                measured = identities(run, leg, previous.get(key) if args.record else None)
                verdict = "recorded"
                if not args.record:
                    try:
                        if want != oracle[key]:
                            raise Failure(f"{key}: scalac changed from {oracle[key]} to {want}")
                        fence(key, previous[key], measured)
                        verdict = judge(key, oracle[key], got, listed.get(key))
                    except Failure as exc:
                        failures.append(str(exc))
                        verdict = "different"
                print(f"{key} {verdict}", flush=True)
                results.append((key, want, got, measured))
            if cell.kind == "twins" and not args.sample:
                twin_fence(run)
            return results

        with ThreadPoolExecutor(max_workers=6) as pool:
            sample_plants = pool.submit(self_test, binary) if args.sample else None
            for results in pool.map(observe, selected):
                for key, want, got, measured in results:
                    records[key], actual[key], bindings[key] = want, got, measured
            if sample_plants is not None:
                sample_plants.result()
    if bindings.keys() != keys:
        raise Failure(f"missing observations: {sorted(keys - bindings.keys())}")
    save(scratch / "observed.jsonl", actual)
    if args.record:
        if args.only and oracle_path.exists():
            records = table(oracle_path, all_keys, partial=True) | records
        bindings = previous | bindings
        save(oracle_path, records)
        write(identity_path, bindings)
    if failures:
        raise Failure("\n".join(sorted(failures)))
    if not args.record and not args.sample:
        self_test(binary)
    print(f"super-accessors: {len(keys)} {'recorded' if args.record else 'as recorded'} "
          f"in {time.monotonic() - start:.1f}s")


if __name__ == "__main__":
    try:
        main()
    except (Failure, OSError, KeyError, ValueError) as exc:
        sys.exit(f"super-accessors: {exc}")
