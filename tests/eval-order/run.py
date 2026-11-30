"""Entry point for the four teq legs and the two oracle recorders."""
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

from table import (LIB, ORACLE, OUT, abnormal, bound, capture, compile_cell, compile_problem, inventory,
                   js_counts, judge, load_records, observation, pending, require)


def main(args):
    OUT.mkdir(parents=True, exist_ok=True)
    cells = inventory()
    if args[:1] == ["--bytes"]:
        require(len(args) == 3, "usage: eval-order.sh --bytes BASE HEAD")
        compare_bytes(cells, args[1:])
        return
    lib, *flags = args
    LIB.unlink(missing_ok=True)
    LIB.symlink_to(Path(lib).resolve())
    if flags in (["--record", "scalac"], ["--record", "scalajs"]):
        from record import record
        record(cells, flags[1])
    else:
        require(flags in ([], ["--add"]), "usage: eval-order.sh [--record scalac|scalajs | --add | --bytes BASE HEAD]")
        run_table(cells, flags)


def compare_bytes(cells, binaries):
    totals = [0, 0, 0, 0]
    print("cell@leg\tbase bytes\thead bytes\tdelta\tlet delta")
    with TemporaryDirectory(dir=OUT) as scratch:
        for name in cells:
            for leg in ("js", "js-std"):
                sizes = []
                for teq in binaries:
                    compiled, file = compile_cell(teq, name, leg, Path(scratch))
                    c = observation({"compile": compiled})["compile"]
                    problem = abnormal(c) or compile_problem(c)
                    require(not problem and c["exit"] in (0, 1), f"{name}@{leg} ({teq}): {problem or c['exit']}")
                    sizes.append(js_counts(file) if file.is_file() else None)
                (base, before), (head, after) = (size or (0, 0) for size in sizes)
                values = base, head, head - base, after - before
                for i, value in enumerate(values):
                    totals[i] += value
                print(f"{name}@{leg}", base if sizes[0] else "-", head if sizes[1] else "-", *values[2:], sep="\t")
    print("sum", *totals, sep="\t")


def run_table(cells, flags):
    teq = os.environ.get("TEQ", "./target/release/teq")
    oracles = {leg: load_records(cells, leg) for leg in set(ORACLE.values())}
    for name in cells:
        jvm = oracles["scalac-jvm"][name][0]["compile"]
        js = oracles["scalajs"][name][0]["compile"]
        require(jvm["exit"] == js["exit"] and (not js["exit"] or js == dict(jvm, diagnostics_from="scalac-jvm")),
                f"{name}: inconsistent Scala.js refusal")
    from plants import self_test
    rows, failures, sizes = [], {}, {}
    for name, sha in cells.items():
        for leg, oracle_leg in ORACLE.items():
            oracle, record_sha = oracles[oracle_leg][name]
            record = capture(teq, name, leg, sha, record_sha)
            test = f"{name}@{leg}"
            note = judge(record, oracle)
            if note:
                failures[test] = note
                rows.append(f"fail {test}\t{pending.clean(note)}")
            else:
                rows.append(f"pass {test}")
            if name in ("inorder", "posargs") and leg in ("js", "js-std"):
                sizes[name, leg] = js_counts(OUT / test / "cell.js") if "std" in record else None
    for leg in ("js", "js-std"):
        pair = sizes["inorder", leg], sizes["posargs", leg]
        require(pair[0] == pair[1] and pair[0] is not None, f"inorder@{leg} bytes: positional twin: {pair}")
    results = OUT / "results.txt"
    results.write_text("\n".join(rows) + "\n")
    listed = pending.read("eval-order")
    bound(failures, listed)
    command = ["python3", "tests/support/pending.py", "eval-order", results, *flags]
    if flags == ["--add"]:
        for test, note in failures.items():
            listed.setdefault(test, pending.clean(note))
        self_test(teq, cells, oracles, listed)
        sys.exit(subprocess.call(command))

    verdict = subprocess.run(command, stdout=subprocess.PIPE, text=True)
    if verdict.returncode == 0:
        self_test(teq, cells, oracles, listed)
    print(verdict.stdout, end="")
    sys.exit(verdict.returncode)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"eval-order: {error}")
