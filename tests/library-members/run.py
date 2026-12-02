#!/usr/bin/env python3
"""Compare the JVM member operands of the last module against independently compiled scalac products.

run.sh --oracle --measure --work DIR writes per-fixture instruction and declaration records.
--oracle --check in a new workspace compiles fresh products and compares the observed record; with --stamp, a
check of every fixture that finds no row moved writes recorder.json, each input of the recorder by its digest
(record.version), and --oracle --measure --stamp writes every fixture's record file in place (a file of equal bytes
is left as it is), then recorder.json. Both stamping runs are their own witness (tests/support/record_inputs.py): the
stamp is refused by name while the run read a file of the tree that it, a record's header or the records do not bind.
--verify-record verifies recorder.json alone.
--whole --measure writes the current compiler's differences to observed.tsv for review as known.tsv.
--whole judges every fixture; the default judges the named cases, row probes and a deterministic module sample.
Methods pair only by binary class, member name and JVM descriptor, including synthetic and lifted methods.
The whole check also runs every planted failure, the default the first of each kind but selftest.WHOLE_ONLY, in
this process.
A run that fails ends on one line, `FAIL library-members: <what, where, the command that mends it>`, and exit 1.
"""
import argparse
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

from capture import compile_all
from fixtures import HERE, ROOT, check_paths, fixtures, sample, unrecorded
from observe import RECORDS
from record import STAMP, RECORD_ALL, proved_recorder, publish_records, stamp, version


def population(suite=HERE):
    """Every fixture with a record file, each with its directory, and no module case without a record file."""
    cases = fixtures(suite)
    check_paths(cases, suite)
    if missing := unrecorded(cases, suite):
        raise ValueError(f"module cases without a record file, {' '.join(missing)}: "
                         "tests/library-members/run.sh --record-new (needs scala-cli and scalac 3.8.4's compiler in "
                         "the coursier cache, offline)")
    return cases


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--oracle", action="store_true")
    mode.add_argument("--record", nargs="+", metavar="FIXTURE")
    mode.add_argument("--record-new", action="store_true")
    mode.add_argument("--verify-record", action="store_true", help=f"verify {STAMP} against the recorder's inputs")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stamp", action="store_true", help=f"with --oracle over every fixture: write {STAMP}")
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("--sample", action="store_true", help="check the gate sample with --oracle")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--jobs", type=int, default=os.environ.get("JOBS"))
    args = parser.parse_args()
    if args.stamp and not (args.oracle and not args.sample):
        parser.error("--stamp proves every fixture: it requires --oracle without --sample")
    if args.sample and (not args.oracle or args.whole):
        parser.error("--sample requires --oracle without --whole")
    if args.oracle and args.measure == args.check:
        parser.error("--oracle requires --measure or --check")
    if (args.record or args.record_new) and (args.sample or args.whole or args.measure or args.check):
        parser.error("recording accepts fixture names, --work and --jobs")
    if args.verify_record and (args.sample or args.measure or args.check or args.work):
        parser.error("--verify-record runs alone")
    try:
        summary = run(args)
    except Exception as exc:
        if not isinstance(exc, ValueError):
            traceback.print_exc()
        print(f"FAIL library-members: {exc}", flush=True)
        return 1
    print(f"library-members: {summary}")
    return 0


def run(args):
    if args.verify_record:
        return f"{HERE.relative_to(ROOT).as_posix()}/{STAMP} is bound to its {proved_recorder()} inputs"
    if args.jobs is None:
        args.jobs = 4 if args.oracle else min(16, os.cpu_count() or 1)
    start = time.monotonic()
    work = args.work
    if work is None:
        base = ROOT / "out/library-members"
        base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(dir=base))
    work = work.resolve()
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    if args.oracle:
        return oracle_run(args, work, library, start)
    return judged(args, work, library, start)


def oracle_run(args, work, library, start):
    """scalac's side recorded again; with --stamp under its witness, which starts before anything of the tree is read."""
    if args.stamp:
        import record_inputs
        witness = record_inputs.Witness(ROOT).start()
    recorded = version()
    cases = fixtures()
    selected = sample(cases) if args.sample else cases
    check_paths(selected)
    compile_all(selected, work, library, args.jobs)
    from observe import oracle
    count, moved = oracle(selected, work, library, args.check)
    if moved:
        shown = " ".join(moved[:5]) + (" ..." if len(moved) > 5 else "")
        raise ValueError(f"{len(moved)} fixtures' regenerated records differ from their record files ({shown}): "
                         f"{RECORD_ALL}")
    if args.check:
        summary = f"{count} of {count} rows match in {len(selected)} record files"
    else:
        summary = f"{count} rows of {len(selected)} fixtures in {work / RECORDS}"
    if args.stamp:
        if args.measure:
            summary += f"; {publish_records(work / RECORDS)} record files rewritten"
        summary += f"; {STAMP} written, the recording read {stamp(recorded, witness, cases)} files of the tree, each bound"
    return f"{summary} ({time.monotonic() - start:.2f} s)"


def judged(args, work, library, start):
    """The suite judged, or the named fixtures recorded, under a stamp that verifies."""
    proved_recorder()
    if args.record or args.record_new:
        from record import record
        return f"{record(args, work, library)} ({time.monotonic() - start:.2f} s)"
    cases = population()
    selected = cases if args.whole else sample(cases)
    from check import clients, read_records
    records = read_records(HERE / RECORDS, cases)
    summary = clients(cases, selected, work, library, args, records=records)
    if not args.measure:
        import selftest
        selftest.BASELINE = records
        passed = selftest.checked(not args.whole, work / "selftest")
        summary += f"; {passed} self-test plants passed"
    return f"{summary} ({time.monotonic() - start:.2f} s)"


if __name__ == "__main__":
    sys.exit(main())
