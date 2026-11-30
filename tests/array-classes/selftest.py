"""Exercise the same file readers, comparisons, verdict and exit status as --check."""
from argparse import Namespace
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from check import VERSION, delta, record_digest
from refusals import same_build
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
             missing_cell=False, version=VERSION, claim=None, reference=passed, oracle=False, corrupt_code=False,
             extra=None, shard=None, twice=False, compiler=None, listed_timeout=False):
        root.mkdir()
        records = [{"id": "s00/P00_00", **reference}, {"id": "s00/P00_02", **size}]
        if twice:
            records.append(records[0])
        body = "".join(json.dumps(r) + "\n" for r in records)
        head = version | {"sha256": hashlib.sha256(body.encode()).hexdigest()}
        if corrupt_code:
            body = body.replace('"E007"', '"E008"')
        (root / "scalac.jsonl").write_text(json.dumps(head) + "\n" + body)
        listed = f's00/P00_00\tproducer\t\t-\t{record_digest(passed)}\t{{"class":"[Ljava.lang.Object;"}}\n'
        if listed_timeout:
            patch = json.dumps(delta(passed, refusal("timed out")))
            listed = f"s00/P00_00\ttimed out\t\t-\t{record_digest(passed)}\t{patch}\n"
        (root / "known.tsv").write_text(listed if known or listed_timeout else "")
        header = {"record": VERSION, "sample": "whole", "oracle": oracle, "binary": "test"}
        if compiler is None:
            (root / "run.json").write_text(json.dumps(header))
        if not missing_shard and compiler is None:
            rows = {"P00_00": first}
            if not missing_cell:
                rows["P00_02"] = second
            if extra:
                rows[extra] = first
            text = json.dumps(rows) if shard is None else shard
            (root / "s00.json").write_text(json.dumps(header) + "\n" + text)
        if claim is not None:
            (root / "claim.json").write_text(json.dumps(claim))
        args = Namespace(tenth=False, oracle=oracle, check=compiler is None, measure=None, claim=root / "claim.json" if claim else None)
        output = StringIO()
        results = root
        if compiler is not None:
            # A measuring run with a compiler that answers --version and then does as the plant says.
            library = root / "library.jar"
            library.write_text("")
            (root / "bin").mkdir()
            fake = root / "bin" / ("scala-cli" if oracle else "teq")
            if compiler != "missing":
                fake.write_text('#!/bin/sh\n[ "$1" = --version ] && { echo planted; exit 0; }\n'
                                'for opt do if [ "$prev" = --diagnostics ]; then : > "$opt"; fi; prev=$opt; done\n'
                                + compiler + "\n")
                fake.chmod(0o755)
            results = root / "results"
        kept = {k: os.environ.get(k) for k in ("TEQ", "SL", "PATH")}
        bound = LIMITS["build"]
        try:
            if compiler is not None:
                os.environ.update(TEQ=str(fake), SL=str(library), PATH=f"{root / 'bin'}{os.pathsep}{kept['PATH']}")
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
    scalac = ("-- [E007] Type Mismatch Error: src/M00.scala:5:4 ---\n"
              "5 |    bad\n  |    ^^^\n  |    Found:    Array[Int]\n1 error found")
    refused = refusal(diagnose(scalac, src, ["M00"])["M00"])
    teq = dict(file="src/M00.scala", line=5, col=5, severity="error", message="Found:    Array[Int]")
    with TemporaryDirectory() as tmp:
        diag = Path(tmp) / "records.jsonl"
        diag.write_text(json.dumps(teq) + "\n")
        same = refusal(diagnose("1 error found", src, ["M00"], diag)["M00"])
    if refused["build"]["id"] != "E007" or not same_build(refused["build"], same["build"]):
        raise ValueError("self-test: refusal readers disagree")

    def altered(**fields):
        return refusal(same["build"] | fields)

    plants = [
        ("P00_00 build: expected", dict(reference=refused, first=altered(line=6))),
        ("P00_00 build: expected", dict(first=same)),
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
        ("P00_00 build: expected", dict(reference=refused, first=altered(message=["different"]))),
        ("P00_00 build: expected", dict(reference=refused, first=altered(column=6))),
        ("corrupt record", dict(reference=refused, first=same, corrupt_code=True)),
        ("oracle build: expected", dict(reference=refused, first=passed, oracle=True)),
    ]
    # A table fails closed: each of these, on either side, fails the run whatever the cells hold.
    row = json.dumps(passed)
    panic = "echo \"thread 'main' panicked at src/main.rs:1:1:\"; "
    located = "echo 'M00.scala:5:5: error: planted'; echo '1 error found'; "
    unlocated = "build failed without a located compiler refusal"
    closed = [
        ("a missing record", "missing ['P00_02']", dict(missing_cell=True)),
        ("a malformed record", "record fields: missing ['output']",
         dict(first={k: v for k, v in passed.items() if k != "output"})),
        ("a malformed record", "Expecting value", dict(shard="no record")),
        ("a duplicated record", "duplicate key P00_00",
         dict(shard='{"P00_00": %s, "P00_00": %s, "P00_02": %s}' % (row, row, json.dumps(size)))),
        ("a duplicated record", "duplicate s00/P00_00", dict(twice=True)),
        ("a record of an unknown cell", "unexpected ['P00_99']", dict(extra="P00_99")),
        ("a timed-out process", "expected 'built', observed 'timed out'", dict(compiler="exec sleep 20")),
        ("a failed process", "compiler exit 3", dict(compiler="exit 3")),
        # The compiler ending abnormally where the cell is listed: the list admits fields, never an ending.
        ("a panic on a listed cell", "unexpected classification panic, listed producer", dict(known=True, compiler=panic + "exit 101")),
        ("a panic on a listed cell", "unexpected classification panic, listed producer", dict(known=True, compiler=located + panic + "exit 1")),
        ("a signal on a listed cell", "unexpected classification signal 11, listed producer", dict(known=True, compiler="kill -SEGV $$")),
        ("a timeout on a listed cell", "unexpected classification timed out, listed producer", dict(known=True, compiler="exec sleep 20")),
        ("a missing binary on a listed cell", "No such file or directory", dict(known=True, compiler="missing")),
        # A refusal is the exit status and the located diagnostic both, from either compiler.
        ("a refusal without its diagnostic", unlocated, dict(compiler="echo '1 error found'; exit 1")),
        ("a diagnostic without its exit status", "compiler exit 0 with an error diagnostic", dict(compiler=located + "exit 0")),
        ("scalac refusing without its diagnostic", unlocated, dict(oracle=True, compiler="echo '1 error found'; exit 1")),
        ("scalac's diagnostic without its exit status", "compiler exit 0 with an error diagnostic",
         dict(oracle=True, compiler="echo '-- [E007] Type Mismatch Error: M00.scala:5:9'; exit 0")),
        ("a changed scalac record under a listed cell", "scalac's record of s00/P00_00 changed since the cell was listed",
         dict(known=True, first=different_class, reference=passed | {"class": "[J"})),
        ("a compiler failing only under --target jvm", "compiler exit 7",
         dict(compiler='case " $* " in *" --target jvm "*) exit 7;; esac; exit 0')),
    ]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        from matrix_records import write_table
        write_table(root / "scalac.jsonl", VERSION, {})
        (root / "known.tsv").write_text("")
        for tenth in (False, True):
            args = Namespace(check=True, oracle=False, tenth=tenth, claim=None, measure=None)
            header = {"record": VERSION, "sample": "tenth" if tenth else "whole", "oracle": False, "binary": "test"}
            (root / "run.json").write_text(json.dumps(header))
            output = StringIO()
            with redirect_stdout(output):
                status = run(args, root, root, {})
            if status != 1 or "empty generated set" not in output.getvalue():
                raise ValueError(f"self-test: empty {header['sample']}, expected refusal, got {status}: {output.getvalue()}")
            print(f"plant empty {header['sample']}: refused")
        case(root / "equal", None)
        case(root / "known", None, first=different_class, known=True)
        case(root / "refusal", None, reference=refused, first=same)
        case(root / "listed-timeout", None, listed_timeout=True, first=refusal("timed out"))
        case(root / "answered", "became equal, take it out", listed_timeout=True)
        for i, (expected, options) in enumerate(plants):
            case(root / str(i), expected, **options)
            reason = ("same place, different message", "same message, one column off",
                      "corrupt scalac code", "oracle refusal changed to built")[i - 15] if i >= 15 else expected
            print(f"plant {i + 1}: refused ({reason})")
        for i, (_, expected, options) in enumerate(closed):
            case(root / f"closed{i}", expected, **options)
    print(f"{len(plants)} of {len(plants)} planted bad records failed", flush=True)
    kinds = list(dict.fromkeys(name for name, _, _ in closed))
    print(f"fails closed: {len(closed)} of {len(closed)} plants failed the run: " + ", ".join(kinds), flush=True)
    print("listed timeout control passed; a listed timeout that answered failed the run", flush=True)
    print("matching refusal control passed", flush=True)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run import run

    selftest(run)
