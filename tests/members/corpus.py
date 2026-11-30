"""The member cases, their compile groups and executable cells."""
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = HERE / "cases"
EXPECTED = HERE / "expected.tsv"
# The oracle's first line: what recorded it. A record under any other header is not this oracle.
HEADER = "# case\tleg\tscalac 3.8.4\tdiagnostics\tstdout"
RUN_LEGS = ("interp", "js-lean", "js-library", "jvm")
CELL_SECONDS = int(os.environ.get("MEMBERS_CELL_SECONDS", 60))


def sources(case):
    library = sorted((case / "library").glob("*.scala"))
    client = sorted((case / "client" if library else case).glob("*.scala"))
    if not client:
        raise ValueError(f"{case.name}: missing sources")
    return library, client


def main_class(files):
    for path in files:
        source = path.read_text()
        method = re.search(r"@main\s+def\s+(\w+)", source)
        if method:
            name = method[1]
        elif re.search(r"\bobject Main\b", source) and re.search(r"\bdef main\s*\(", source):
            name = "Main"
        else:
            continue
        package = re.search(r"^package (\w+(?:\.\w+)*)\s*$", source, re.M)
        return f"{package[1]}.{name}" if package else name
    return None


def legs(case):
    return ("check", *RUN_LEGS) if main_class(sources(case)[1]) else ("check",)


ADAPTATION = CASES / "adaptation"


def cases():
    top = [p for p in CASES.iterdir() if p.is_dir() and p != ADAPTATION]
    nested = [p for p in ADAPTATION.iterdir() if p.is_dir()]
    inventory = sorted(top + nested, key=lambda p: p.name)
    if len({p.name for p in inventory}) != len(inventory):
        raise ValueError("duplicate member case name")
    return inventory
