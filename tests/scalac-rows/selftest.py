"""Exercise the record reader, judge, verdict and process status with planted observations."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check import ROOT, diagnostic, version


def selftest(run, observe_cell):
    value = {"kind": "value", "exit": 0, "stdout": "ok\n", "error": None, "warnings": [], "exception": None}
    scratch = ROOT / "out"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        suite = Path(tmp)
        platform = {"id": "r0001", "platform": "jvm"}
        unavailable = {"id": "r0001", "platform": "js", "unavailable": "JVM only"}
        plants = 0

        def line(row):
            return json.dumps(row) + "\n"

        def case(want, got, listed="", failure=None, records=None, observe=None, detail=None):
            nonlocal plants
            if records is None:
                records = line(platform | want) + line(unavailable)
            (suite / "scalac.jsonl").write_text(line(version()) + records)
            (suite / "known.tsv").write_text(listed)
            (suite / "claim.json").write_text('{"rows left out": 0}')
            if observe is None:
                observe = lambda cells: ((k, got, 0) for k in cells)
            output = StringIO()
            with redirect_stdout(output):
                status = run(suite, {"r0001": {}}, True, observe)
            missing = [msg for msg in (failure, detail) if msg and msg not in output.getvalue()]
            if status != int(failure is not None) or missing:
                raise ValueError(f"self-test expected {failure or 'success'}, got exit {status}: {output.getvalue().strip()}")

            if failure:
                plants += 1

        wrong = "r0001/jvm is unequal and unlisted"
        listed = "r0001/jvm\tvalue\n"
        case(value, value)
        case(value | {"stdout": "changed"}, value, failure=wrong)
        for record in ({k: v for k, v in value.items() if k != "error"}, value | {"kind": "other"}):
            case(record, value, failure="invalid record fields or kind")
        d = diagnostic("E007", "Main.scala", 2, 4, ["Found: Int", "Required: String"])
        refusal = value | {"kind": "refusal", "exit": 1, "stdout": "", "error": d}
        case(refusal, refusal | {"error": d | {"code": None}})
        case(refusal, refusal | {"error": d | {"lines": ["Found: Int", "Required: Long"]}}, failure=wrong)
        other = d | {"line": 3}
        warning = value | {"kind": "warning", "exit": 1, "warnings": [d, other]}
        case(warning, warning)
        case(warning, warning | {"warnings": [other, d]}, failure=wrong)
        case(warning, warning | {"kind": "refusal", "error": d}, failure=wrong)

        valid = line(platform | value) + line(unavailable)
        case(value, value, records=line(unavailable), failure="missing platform records: [('r0001', 'jvm')]")
        case(value, value, records=valid + "{", failure="malformed platform record on line 4")
        case(value, value, records=valid + line(platform | value), failure="duplicate platform record ('r0001', 'jvm')")
        case(value, value, records=valid + line(platform | value | {"id": "r9999"}),
             failure="unknown platform record ('r9999', 'jvm')")

        def measured(cells):
            spec = {"options": [], "main": "Main", "args": []}
            with TemporaryDirectory(dir=suite) as work:
                for cell in cells:
                    if cell == "r0001/jvm":
                        yield observe_cell(cell, spec, Path(work), None, suite / "missing-teq", "library.jar")
                    else:
                        yield cell, value, 0

        built = subprocess.CompletedProcess([], 0, b"", b"")
        timeout = subprocess.TimeoutExpired("java", 1)
        with patch("subprocess.run", side_effect=[built, timeout]):
            case(value, value, observe=measured, failure=wrong, detail="run timed out after 1 s")
        with patch("subprocess.run", side_effect=[built, timeout]):
            case(value, value, listed="r0001/jvm\ttimeout\n", observe=measured)
        for outcomes in ([subprocess.CompletedProcess([], -9, b"", b"")],
                         [built, subprocess.CompletedProcess([], -9, b"", b"")]):
            with patch("subprocess.run", side_effect=outcomes):
                case(value, value, listed="r0001/jvm\tsignal\n", observe=measured)
        # The review's plant: the build panics where the list names a wrong value; and a list by cell name alone.
        with patch("subprocess.run", side_effect=[subprocess.CompletedProcess([], 101, b"", b"thread 'main' panicked at planted\n")]):
            case(value, value, listed=listed, observe=measured, failure="r0001/jvm is listed as value, observed panic")
        case(value, value | {"stdout": "changed"}, listed="r0001/jvm\n", failure="each with its kind of result")
        with patch("subprocess.run", side_effect=[built, subprocess.CompletedProcess([], 0, b"ok\n", b"")]):
            case(value, value, listed=listed, observe=measured, failure="r0001/jvm is equal and still listed")
        case(value, value, listed=listed, observe=measured, failure="No such file or directory", detail="missing-teq")
    print(f"scalac-rows: {plants} of 15 planted bad records failed", flush=True)
    if plants != 15:
        raise ValueError("incomplete self-test")


if __name__ == "__main__":
    from run import observe_cell, run
    selftest(run, observe_cell)
