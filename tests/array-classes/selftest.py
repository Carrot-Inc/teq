"""Exercise the same file readers, comparisons, verdict and exit status as --check."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from check import VERSION
from generate import Cell
from observe import LIMITS, diagnose, observation, refusal


def selftest(run):
    parameter = Cell("M00", "C000", "Array.apply", "method parameter", "Array[Int]", "array")
    length = Cell("M00", "C002", "Array.apply", "xs.length", "Array[Int]", "array")
    matrix = {"s00": ({}, {"P00_00": parameter, "P00_02": length})}
    listing = "  public void focus(int[]);\n    descriptor: ([I)V\n    Code:\n       0: return\n"
    passed = observation(0, "class=[I\npassed\n", parameter, listing)
    different_class = observation(0, "class=[Ljava.lang.Object;\npassed\n", parameter, listing)
    listing = listing.replace("return", "arraylength")
    size = observation(0, "class=[I\n1\n", length, listing)
    different_desc = observation(0, "class=[I\n1\n", length, listing.replace("([I)V", "(Ljava/lang/Object;)V"))
    if size["operation"] != different_desc["operation"] or size["operation"] != "arraylength":
        raise ValueError("self-test: missing arraylength in the descriptor plant")

    def case(root, expected, first=passed, second=size, known=False, missing_shard=False,
             missing_cell=False, version=VERSION, claim=None, reference=passed, extra=None, shard=None,
             twice=False, compiler=None):
        root.mkdir()
        records = [version, {"id": "s00/P00_00", **reference}, {"id": "s00/P00_02", **size}]
        if twice:
            records.append(records[1])
        (root / "scalac.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
        listed = 's00/P00_00\tproducer\t\t{"class":"[Ljava.lang.Object;"}\n'
        (root / "known.tsv").write_text(listed if known else "")
        header = {"record": VERSION, "sample": "whole", "oracle": False, "binary": "test"}
        (root / "run.json").write_text(json.dumps(header))
        if not missing_shard:
            rows = {"P00_00": first}
            if not missing_cell:
                rows["P00_02"] = second
            if extra:
                rows[extra] = first
            text = json.dumps(rows) if shard is None else shard
            (root / "s00.json").write_text(json.dumps(header) + "\n" + text)
        if claim is not None:
            (root / "claim.json").write_text(json.dumps(claim))
        args = Namespace(tenth=False, oracle=False, check=compiler is None, measure=None,
                         claim=root / "claim.json" if claim else None)
        output = StringIO()
        results = root
        if compiler is not None:
            # A measuring run with a compiler that answers --version and then does as the plant says.
            (root / "run.json").unlink()
            (root / "s00.json").unlink()
            fake = root / "compiler"
            fake.write_text('#!/bin/sh\n[ "$1" = --version ] && { echo planted; exit 0; }\n' + compiler + "\n")
            fake.chmod(0o755)
            results = root / "results"
        kept = {k: os.environ.get(k) for k in ("TEQ", "SL")}
        bound = LIMITS["build"]
        try:
            if compiler is not None:
                os.environ.update(TEQ=str(fake), SL=str(fake))
                LIMITS["build"] = 1
            with redirect_stdout(output):
                status = run(args, results, root, matrix)
        finally:
            LIMITS["build"] = bound
            for k, v in kept.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        if expected is None:
            if status != 0:
                raise ValueError(f"self-test: control failed: {output.getvalue()}")
        elif status != 1 or expected not in output.getvalue():
            raise ValueError(f"self-test: expected exit 1 and '{expected}'; got {status}: {output.getvalue()}")

    src = Path("src")
    scalac = "-- [E007] Type Mismatch Error: src/M00.scala:5:9\n1 error found"
    teq = "src/M00.scala:5:5: error: Found:    Array[Int]\n1 error found"

    def first_refusal(text):
        return refusal(diagnose(text, src, ["M00"])["M00"])

    refused = first_refusal(scalac)
    same_line = first_refusal(teq)
    if refused["build"] != "refused M00.scala:5" or refused != same_line:
        raise ValueError("self-test: same-line refusals differ from the expected record")

    plants = [
        ("P00_00 build: expected", dict(reference=refused, first=refusal("M00.scala:6"))),
        ("P00_00 build: expected", dict(first=same_line)),
        ("P00_00 build: expected", dict(reference=refused)),
        ("P00_00 class: expected", dict(first=different_class)),
        ("P00_02 descriptor: expected", dict(second=different_desc)),
        ("P00_02 operation: expected", dict(second=size | {"operation": "aaload"})),
        ("P00_02 output: expected", dict(second=size | {"output": "2\n"})),
        ("P00_00: jointly successful cell now fails", dict(first=passed | {"status": 1})),
        ("P00_00: became equal, take it out", dict(known=True)),
        ("P00_00: unexpected classification consumer, listed producer",
         dict(known=True, first=passed | {"descriptor": "(Ljava/lang/Object;)V"})),
        ("P00_00 class: expected", dict(known=True, first=passed | {"class": "[J"})),
        ("missing shard s00.json", dict(missing_shard=True)),
        ("missing ['P00_02']", dict(missing_cell=True)),
        ("record version differs from generator", dict(version=VERSION | {"generator": "old"})),
        ("claim jointly successful: expected 1, observed 2", dict(claim={
            "wrong allocation classes": 0, "consumer-only at marked use": 0, "class-value controls": 0,
            "equal at marked use": 2, "jointly successful": 1, "newly unequal at marked use": 0, "newly failing": 0,
        })),
    ]
    # A table fails closed: each of these, on either side, fails the run whatever the cells hold.
    row = json.dumps(passed)
    closed = [
        ("a missing record", "missing ['P00_02']", dict(missing_cell=True)),
        ("a malformed record", "record fields: missing ['output']",
         dict(first={k: v for k, v in passed.items() if k != "output"})),
        ("a malformed record", "Expecting value", dict(shard="no record")),
        ("a duplicated record", "duplicate key P00_00",
         dict(shard='{"P00_00": %s, "P00_00": %s, "P00_02": %s}' % (row, row, json.dumps(size)))),
        ("a duplicated record", "duplicate s00/P00_00", dict(twice=True)),
        ("a record of an unknown cell", "unexpected ['P00_99']", dict(extra="P00_99")),
        ("a timed-out process", "timed out after 1 seconds", dict(compiler="exec sleep 20")),
        ("a failed process", "compiler exit 3", dict(compiler="exit 3")),
    ]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        case(root / "equal", None)
        case(root / "known", None, first=different_class, known=True)
        case(root / "same-line", None, reference=refused, first=same_line)
        for i, (expected, options) in enumerate(plants):
            case(root / str(i), expected, **options)
        for i, (_, expected, options) in enumerate(closed):
            case(root / f"closed{i}", expected, **options)
    print(f"{len(plants)} of {len(plants)} planted bad records failed", flush=True)
    kinds = list(dict.fromkeys(name for name, _, _ in closed))
    print(f"fails closed: {len(closed)} of {len(closed)} plants failed the run: " + ", ".join(kinds), flush=True)
    print("same-line refusal control passed", flush=True)
