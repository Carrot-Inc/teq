"""Judge every applicable leg, holding each pending entry to its oracle and observed difference."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from capture import capture
from corpus import EXPECTED, JDK_RELEASE, OUT, ROOT, applicable, cells, digest, encode, inventory
from observe import difference, fingerprint, libraries, observe
from records import read

sys.path.insert(0, str(ROOT / "tests/support"))
import pending


def collect(cases, work, records=EXPECTED, allow_no_js_oracle=False):
    """Observe the corpus once and return its judge for a set of oracle records."""
    start = time.monotonic()
    binary = Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve()
    version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip() if binary.exists() else "missing"
    for tool in ("node", "java"):
        if not shutil.which(tool):
            raise ValueError(f"missing harness executable {tool}")
    # The records hold one JDK release's API (corpus.JDK_RELEASE, read from ct.sym by --release): a JDK's ct.sym holds
    # only the releases before its own, so a JDK at that release or older has none to read.
    shown = subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=60).stderr
    found = re.search(r'version "(\d+)', shown)
    if not found or int(found[1]) <= JDK_RELEASE:
        raise ValueError(f"the records hold JDK release {JDK_RELEASE}: this machine's java is "
                         f"{found[1] if found else 'unknown'} ({shown.splitlines()[0] if shown else 'no output'})")
    keys = cells(cases)
    # A missing platform oracle must be explicitly omitted before preparing its libraries.
    omitted = set()
    if allow_no_js_oracle:
        omitted = {key for key, r in read(records, cases).items() if r["scope"] == "no oracle"}
    paths = libraries({n: c for n, c in cases.items() if (n, "js-lean") not in omitted or c.platforms == "both"}, work)

    def run(key):
        name, leg = key
        if key not in omitted and applicable(keys[key], leg):
            return observe(keys[key], leg, binary, version, paths, work / (name + "_" + leg))

    with ThreadPoolExecutor(int(os.environ.get("LIBRARY_VALS_JOBS", 6))) as pool:
        actual = dict(zip(keys, pool.map(run, keys)))

    def judge(path, *, relist=(), add=False, update=False):
        listed = pending.read("library-vals")
        records = read(path, cases)
        changes = {}
        failures = {}
        ran = set()
        skipped = {}
        with (work / "actual.tsv").open("w") as f:
            for key, c in keys.items():
                cell = "/".join(key)
                want = records[key]
                if want["scope"] == "no oracle":
                    if key not in omitted:
                        raise ValueError(f"{cell} has no oracle: {want['reason']}")
                    skipped[cell] = "no oracle: " + want["reason"]
                    continue
                if not applicable(c, key[1]):
                    skipped[cell] = want["reason"]
                    continue
                got = actual[key]
                if not got:
                    raise ValueError(f"missing observation {cell}")
                print(cell, encode(got), sep="\t", file=f)
                ran.add(cell)
                reason = difference(want, got)
                if reason:
                    note = (pending.clean(reason) + " [scalac " + digest(encode(want).encode()) +
                            " teq " + fingerprint(got, work) + "]")
                    failures[cell] = note
                    if cell in listed and listed[cell] != note:
                        changes[cell] = note
        (work / "actual.tsv").replace(OUT / "actual.tsv")
        relist = set(relist)
        if relist - changes.keys():
            raise ValueError("no changed listed difference for " + min(relist - changes.keys()))
        if changes.keys() - relist:
            for cell in sorted(changes.keys() - relist):
                print(f"{cell}\t{changes[cell]} (listed: {listed[cell]})")
            return 1
        with (work / "results").open("w") as f:
            for cell in sorted(ran):
                print("fail " + cell + "\t" + failures[cell] if cell in failures else "pass " + cell, file=f)
            for cell, reason in sorted(skipped.items()):
                print("skip " + cell + "\t" + reason, file=f)
        print(f"library-vals: {len(cases)} cases, {len(ran)} executions or compiler outcomes, "
              f"{len(omitted)} without an oracle, {len(skipped)-len(omitted)} without a counterpart, {time.monotonic()-start:.1f}s")
        flags = (["--add"] if add else []) + (["--update"] if update else [])
        status = pending.main(["library-vals", str(work / "results"), *flags])
        if not status and relist:
            for cell in sorted(relist):
                print(f"re-listed {cell}\n  was {listed[cell]}\n  now {changes[cell]}")
                listed[cell] = changes[cell]
            pending.write("library-vals", listed)
            pending.write_board_list("library-vals", ran, failures, skipped)
        return status

    return judge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=EXPECTED)
    parser.add_argument("--allow-no-js-oracle", action="store_true",
                        help="omit Scala.js cells if the pinned Scala.js dependencies are unavailable")
    action = parser.add_mutually_exclusive_group()
    for opt in ("capture", "add", "update"):
        action.add_argument("--" + opt, action="store_true")
    action.add_argument("--relist", nargs="+", default=[])
    action.add_argument("--self-test", nargs="?", const="all")
    args = parser.parse_args()
    if args.records != EXPECTED and (args.add or args.update or args.relist):
        parser.error("only the suite oracle can update pending entries")
    cases = inventory()
    if args.capture:
        capture(cases, args.records, args.allow_no_js_oracle)
    elif args.self_test:
        from plants import self_test
        return self_test(args.self_test, cases, collect)
    else:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            work = Path(tmp)
            judge = collect(cases, work, args.records, args.allow_no_js_oracle)
            return judge(args.records, relist=args.relist, add=args.add, update=args.update)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        sys.exit(f"library-vals: invalid run: {e}")
