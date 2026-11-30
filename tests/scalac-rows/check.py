"""Read and compare platform records and the sorted list of unequal cells."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import comparable

TARGETS = {"interp": "jvm", "js-lean": "js", "js-sl": "js", "jvm": "jvm"}
FIELDS = {"kind", "exit", "stdout", "error", "warnings", "exception"}
SCALA = "3.8.4"


def version():
    generator = hashlib.sha256()
    for filename in ("record.py", "RowCompiler.java"):
        generator.update((HERE / filename).read_bytes())
    return {"format": 1, "scalac": SCALA, "generator": generator.hexdigest()}


def diagnostic(code, file, line, col, lines):
    return {"code": code, "file": file, "line": line, "col": col, "text": lines[0], "lines": lines}


def compared(severity, d):
    result = comparable(d.get("severity", severity), d["file"], d["line"], d["col"], d["lines"])
    return result[0] if result else None


def warning_option(options):
    return any(s.startswith("-W") or s in ("-deprecation", "-feature", "-unchecked") for s in options)


def observation(status, errors, warnings, warning_options):
    first = next((d for d in errors if compared("error", d) is not None), None)
    kind = "refusal" if status and first else "warning" if warning_options else "value"
    return {"kind": kind, "exit": status, "stdout": "", "error": first, "warnings": warnings, "exception": None}


def runtime(record, process):
    record["exit"] = process.returncode
    record["stdout"] = process.stdout.decode()
    stderr = process.stderr.decode()
    if process.returncode:
        cls = re.search(r'^Exception in thread "[^"]+" ([\w.$]+)(?=:|$)', stderr, re.M)
        if not cls:
            cls = re.search(r"^(?:[\w.$]+ \[([\w.$]+)\]|([\w.$]+))(?::[^\n]*)?\n\s+at ", stderr, re.M)
        record["exception"] = next(v for v in cls.groups() if v) if cls else None
    return record


def equal(want, got):
    if got["kind"] == "failed":
        return False
    if want["kind"] == "refusal":
        return (got["kind"] == "refusal" and got["exit"] == 1
                and compared("error", want["error"]) == compared("error", got["error"]))
    if want["kind"] == "warning":
        def sequence(row):
            return [compared("warning", d) for d in row["warnings"]]
        return got["kind"] == "warning" and want["exit"] == got["exit"] and sequence(want) == sequence(got)
    return (got["kind"] == "value" and (want["exit"] == 0) == (got["exit"] == 0)
            and want["stdout"].removesuffix("\n") == got["stdout"].removesuffix("\n")
            and (want["exception"] is None or want["exception"] == got["exception"]))


def validate(record):
    if set(record) == {"unavailable"} and isinstance(record["unavailable"], str) and record["unavailable"]:
        return
    if set(record) != FIELDS or record["kind"] not in ("value", "refusal", "warning"):
        raise ValueError(f"invalid record fields or kind: {record}")
    if (type(record["exit"]) != int or record["exit"] < 0 or not isinstance(record["stdout"], str)
            or not isinstance(record["warnings"], list)
            or not (record["exception"] is None or isinstance(record["exception"], str))):
        raise ValueError(f"invalid observation: {record}")
    refusal = record["kind"] == "refusal"
    if refusal != (record["error"] is not None) or refusal and (record["exit"] != 1 or record["stdout"]):
        raise ValueError(f"invalid refusal: {record}")
    for d in [*record["warnings"], *([record["error"]] if refusal else [])]:
        if (not isinstance(d, dict) or set(d) - {"severity"} != {"code", "file", "line", "col", "text", "lines"}
                or "severity" in d and d["severity"] != "migration warning" or not isinstance(d["lines"], list) or not d["lines"]
                or not all(isinstance(s, str) for s in d["lines"]) or d["text"] != d["lines"][0]
                or not (d["code"] is None or isinstance(d["code"], str) and re.fullmatch(r"E\d+", d["code"]))
                or not (d["file"] is None or isinstance(d["file"], str))
                or (d["file"] is None and (d["line"], d["col"]) != (None, None))
                or (d["file"] is not None and not all(type(d[k]) == int and d[k] > 0 for k in ("line", "col")))):
            raise ValueError(f"invalid diagnostic: {d}")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate record field {key}")
        result[key] = value
    return result


def read_records(path, ids):
    expected = {(i, p) for i in ids for p in TARGETS.values()}
    records = {}
    with path.open() as f:
        if json.loads(f.readline(), object_pairs_hook=unique) != version():
            raise ValueError("scalac record header differs from recorder")
        for number, line in enumerate(f, 2):
            try:
                row = json.loads(line, object_pairs_hook=unique)
                if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("id", "platform")):
                    raise ValueError("expected a record with an id and platform")
            except ValueError as error:
                raise ValueError(f"malformed platform record on line {number}: {error}") from error
            key = row.pop("id"), row.pop("platform")
            if key not in expected:
                raise ValueError(f"unknown platform record {key}")
            validate(row)
            if key in records:
                raise ValueError(f"duplicate platform record {key}")
            records[key] = row
    if missing := expected - records.keys():
        raise ValueError(f"missing platform records: {sorted(missing)}")
    return records


def cells_for(records, ids):
    return {key + "/" + target: records[key, platform] for key in ids for target, platform in TARGETS.items()
            if "unavailable" not in records[key, platform]}


# A listed cell's kind of result: the observation's kind, or a failure's cause; a list by cell name alone is no list.
LISTED = ("value", "refusal", "warning", "timeout", "signal", "panic", "stack overflow", "failed")


def read_known(suite, cells):
    lines = (suite / "known.tsv").read_text().splitlines()
    known = dict(line.split("\t", 1) for line in lines if line.count("\t") == 1)
    if (len(known) != len(lines) or list(known) != sorted(known) or known.keys() - cells.keys()
            or not set(known.values()) <= set(LISTED)):
        raise ValueError("known.tsv must contain sorted, unique cell ids from the suite, each with its kind of result")
    return known


def observed_kind(got):
    return got.get("cause", "failed") if got["kind"] == "failed" else got["kind"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="List the unequal cells with scalac's diagnostic codes.")
    parser.add_argument("--list", action="store_true", required=True)
    parser.parse_args()
    ids = sorted(p.name for p in (HERE / "rows").iterdir())
    cells = cells_for(read_records(HERE / "scalac.jsonl", ids), ids)
    for cell in sorted(read_known(HERE, cells)):
        row = cells[cell]
        diags = [row["error"]] if row["kind"] == "refusal" else row["warnings"]
        print("\t".join([cell, row["kind"], *(d["code"] or "-" for d in diags)]))
