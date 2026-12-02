"""The first located error for each source in a matrix compilation."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
from dotty import comparable, read_teq_diagnostics
from matrix_records import exact_ids, parse
from harness import SCALAC_BARE, SCALAC_BOX, scalac_diagnostics, teq_diagnostics


def scalac_errors(text, src):
    for box in re.split(r"(?m)(?=^-- )", text):
        header = box.partition("\n")[0]
        bare = SCALAC_BARE.match(header)
        if bare and bare[1] == "Error":
            raise ValueError("unlocated scalac error: " + box)
        if not SCALAC_BOX.match(header):
            continue
        [(severity, file, line, column, message)] = scalac_diagnostics(box)
        if severity != "error":
            continue
        code = re.match(r"-- \[(E\d+)\]", header)
        error = dict(severity=severity, file=file, line=line, column=column,
                     id=code[1] if code else None,
                     message=[s.replace(str(src) + "/", "") for s in message])
        if not column or not message:
            error["reader"] = "blind"
        yield error


def teq_errors(path, src):
    for d in read_teq_diagnostics(path, reader=parse):
        if d["severity"] == "error":
            if not isinstance(d.get("file"), str) or not d["file"] or not isinstance(d.get("message"), str):
                raise ValueError(f"unlocated teq error: {d}")
            yield dict(severity="error", file=Path(d["file"]).name, line=d["line"], column=d["col"],
                       message=d["message"].replace(str(src) + "/", "").split("\n"))


def check_success(text, diagnostics):
    if re.search(r"^\d+ errors? found$|^-- .*Error:|\.scala:\d+:\d+: error: ", text, re.M):
        raise ValueError(f"compiler exit 0 with an error diagnostic: {text}")
    if diagnostics is not None:
        check_teq_success(text, diagnostics)


def check_teq_success(text, diagnostics):
    if any(d[0] == "error" for d in teq_diagnostics(text)):
        raise ValueError(f"compiler exit 0 with an error diagnostic: {text}")
    if diagnostics.exists():
        for diag in read_teq_diagnostics(diagnostics, reader=parse):
            if diag["severity"] == "error":
                raise ValueError(f"compiler exit 0 with an error diagnostic: {diag}")


def diagnose(text, src, names, diagnostics=None):
    if ("panicked" in text or "An unhandled exception was thrown in the compiler." in text
            or not re.search(r"^\d+ errors? found$", text, re.M)):
        raise ValueError("build failed without a completed compiler report:\n" + text)
    errors = scalac_errors(text, src) if diagnostics is None else teq_errors(diagnostics, src)
    by_source = {}
    for error in errors:
        name = Path(error["file"]).stem
        if name not in names:
            raise ValueError(f"error outside compilation cells: {error}")
        validate_error(error, oracle=diagnostics is None)
        by_source.setdefault(name, error)
    if not by_source:
        raise ValueError("build failed without a located compiler refusal:\n" + text)
    return by_source


def same_build(left, right):
    if not isinstance(left, dict) or not isinstance(right, dict):
        return left == right
    if left.get("reader") or right.get("reader"):
        return False

    def judged(d):
        return comparable(d["severity"], d["file"], d["line"], d["column"], d["message"])[0]

    return judged(left) == judged(right)


def validate_error(error, oracle):
    if not isinstance(error, dict):
        raise ValueError("invalid refusal")
    keys = {"severity", "file", "line", "column", "message"}
    if oracle:
        keys.add("id")
        if error.get("id") is not None and not (isinstance(error["id"], str) and re.fullmatch(r"E[0-9]+", error["id"])):
            raise ValueError("invalid scalac code")
        if error.get("reader") == "blind":
            keys.add("reader")
    exact_ids("first error", keys, error)
    if (error["severity"] != "error" or not isinstance(error["file"], str)
            or type(error["line"]) != int or error["line"] < 1 or type(error["column"]) != int
            or error["column"] < 0 or not isinstance(error["message"], list)
            or not all(isinstance(s, str) for s in error["message"])
            or bool(error.get("reader")) != (not error["column"] or not error["message"])):
        raise ValueError("invalid refusal")
