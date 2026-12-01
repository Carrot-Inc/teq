#!/usr/bin/env python3
"""Compare the JVM member operands of the last module against independently compiled scalac products.

run.sh --oracle --measure --work DIR writes the instruction and declaration record scalac.jsonl.gz.
--oracle --check in a new workspace compiles fresh products and compares the observed record.
--whole --measure writes the current compiler's differences to observed.tsv for review as known.tsv.
--whole judges every fixture; the default judges the named cases, row probes and a deterministic module sample.
Methods pair only by binary class, member name and JVM descriptor, including synthetic and lifted methods.
The whole check also runs every planted failure, the default the first of each of selftest.py's groups.
"""
import argparse
import gzip
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from capture import compile_all
from fixtures import HERE, ROOT, fixtures


GROUP_NAMES = ("resolution", "operands", "records", "compiler", "endings", "status", "bindings",
               "options", "cache", "cross-cache", "polymorphic")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", action="store_true")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--jobs", type=int, default=os.environ.get("JOBS"))
    args = parser.parse_args()
    if args.jobs is None:
        args.jobs = 4 if args.oracle else min(16, os.cpu_count() or 1)
    start = time.monotonic()
    work = args.work
    if work is None:
        base = ROOT / "out/library-members"
        base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(dir=base))
    work = work.resolve()
    cases = fixtures()
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    if args.oracle:
        if args.measure == args.check:
            parser.error("--oracle requires --measure or --check")
        compile_all(cases, work, library, args.jobs)
        from observe import RECORD, oracle
        summary = oracle(cases, work, library, args.check)
        if args.check:
            with gzip.open(work / RECORD) as actual, gzip.open(HERE / RECORD) as expected:
                if actual.read() != expected.read():
                    raise ValueError(f"regenerated scalac record differs from {HERE / RECORD}")
    else:
        from check import clients
        summary = clients(cases, work, library, args)
        if not args.measure:
            planted = subprocess.run([sys.executable, HERE / "selftest.py", *([] if args.whole else ["--sample"]),
                                      "--work", work / "selftest"], stdout=subprocess.PIPE, text=True, timeout=1200)
            sys.stdout.write(planted.stdout)
            from plant_counts import check_summary
            if planted.returncode:
                raise ValueError("library-members: the planted failures did not all fail the run")
            passed = check_summary("library-members", planted.stdout, (*GROUP_NAMES, "option drops"))
            summary += f"; {passed} planted failures each failed its run"
    print(f"library-members: {summary} ({time.monotonic() - start:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
