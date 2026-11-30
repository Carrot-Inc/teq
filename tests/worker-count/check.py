import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tests/board"))
from dotty import comparable  # noqa: E402
OUT = HERE.parents[1] / "out" / "worker-count"
COUNTS = ("1", "2", "4", "8", "default")


def checked(command, limit):
    return subprocess.run(command, timeout=limit, text=True, capture_output=True, check=True)


def scala_library():
    path = Path(os.environ["SL"]).resolve()
    if not path.is_file():
        raise ValueError(f"missing scala-library jar: {path}")
    return path


def cases():
    sources = sorted((HERE / "cases").glob("*.scala"))
    if len(sources) != 100 or any(not re.fullmatch(r"c[0-9]+", p.stem) for p in sources):
        raise ValueError("expected 100 worker-count programs")
    return {p.stem: p for p in sources}


def answer(kind, detail, oracle, listed=False):
    value = json.loads(detail)
    if kind == "output" and isinstance(value, str):
        return kind, value
    # A refusal is its exit status and its first error whole, compared as the board compares one (`comparable`).
    error = value.get("error") if isinstance(value, dict) and value.get("exit") == 1 else None
    if (kind == "refused" and isinstance(error, list) and len(error) == 4 and (error[0] is None or isinstance(error[0], str))
            and all(type(i) is int and i >= 0 for i in error[1:3]) and error[3] and all(isinstance(l, str) for l in error[3])):
        shown = comparable("error", *error)
        if shown:
            return kind, shown[0]
    if not oracle and not listed:
        if kind == "timeout" and value == "build":
            return kind, value
        if kind == "crash" and type(value) is int and value != 0:
            return kind, value
    raise ValueError(f"malformed {kind} answer: {detail}")


def read_answers(path, wanted, *, oracle=False):
    records = {}
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if oracle:
            key, kind, detail = fields
        else:
            name, count, kind, detail = fields
            key = (name, count)
        if key in records:
            raise ValueError(f"{path}: duplicate {key}")
        if key not in wanted:
            raise ValueError(f"{path}: unknown {key}")
        records[key] = answer(kind, detail, oracle)
    missing = set(wanted) - records.keys()
    if missing:
        raise ValueError(f"{path}: missing {sorted(missing)}")
    return records


def known_answers(path, sources):
    known = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        name, row, workers, kind, detail, oracle_kind, oracle_detail = line.split("\t")
        counts = COUNTS if workers == "all" else workers.split(",")
        if name not in sources or not row or not set(counts) <= set(COUNTS):
            raise ValueError(f"{path}: unknown case, row or count: {line}")
        for count in counts:
            key = (name, count)
            if key in known:
                raise ValueError(f"{path}: duplicate {key}")
            # teq's listed answer, and scalac's record it was listed against.
            # A listing names an output or a refusal, never an abnormal end (a timeout or a crash is red whatever is listed).
            known[key] = answer(kind, detail, oracle=False, listed=True), answer(oracle_kind, oracle_detail, oracle=True)
    return known


def judge(reference, measured, known):
    unequal = set()
    problems = []
    for key, answer in measured.items():
        name, count = key
        if answer[0] in ("timeout", "crash"):
            problems.append(f"{name} {count}: the compiler ended abnormally: {answer!r}")
            unequal.add(name)
            continue
        if answer != reference[name]:
            unequal.add(name)
        listed, against = known.get(key, (reference[name], reference[name]))
        if against != reference[name]:
            problems.append(f"{name} {count}: listed against scalac's {against!r}, the record is {reference[name]!r}")
        if key in known and reference[name] == listed:
            problems.append(f"{name} {count}: listed answer equals scalac")
        expected = listed
        if answer != expected:
            problems.append(f"{name} {count}: expected {expected!r}, got {answer!r}")
    if problems:
        raise ValueError("\n".join(problems))
    return len(unequal)
