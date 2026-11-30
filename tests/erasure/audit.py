"""Join the ending landing 3 and 4 rows of an audit ledger against the measured cells."""
import argparse
from collections import Counter
from pathlib import Path
import re

from row_cases import table_rows
from matrix_records import parse

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    expected = [f"{row['report']}-{row['row']}" for row in table_rows(args.ledger)
                if row["outcome"] == "ENDS" and re.match(r"in landing [34]\b", row["disposition"])]
    rows = list(table_rows(HERE / "rows.tsv"))
    actual = [row["row"] for row in rows]
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    print(f"audit: {len(expected)} ids", *expected)
    print(f"audit only: {missing}; suite only: {extra}")
    counts = Counter(row["verdict"] or "unresolved" for row in rows)
    for verdict, count in sorted(counts.items()):
        print(f"{verdict}: {count}")
    cells = set()
    known = {}
    for suite in (HERE, HERE.parent / "array-classes"):
        with (suite / "scalac.jsonl").open() as source:
            next(source)
            for line in source:
                cell = parse(line)["id"]
                if cell in cells:
                    raise ValueError(f"{suite}/scalac.jsonl: duplicate cell {cell}")
                cells.add(cell)
        with (suite / "known.tsv").open() as source:
            for line in source:
                if line.startswith("#"):
                    continue
                fields = line.rstrip("\n").split("\t")
                if fields[0] in known:
                    raise ValueError(f"{suite}/known.tsv: duplicate cell {fields[0]}")
                if suite == HERE:
                    known[fields[0]] = set(fields[-1].split(","))
                else:
                    known[fields[0]] = set(re.findall(r"\(([a-z]+[0-9]*-[0-9]+)\)", fields[2]))
    bad = []
    for row in rows:
        first, second, verdict = row["cell"], row["second cell"], row["verdict"]
        if not row["evidence"] or first not in cells or (second != "-" and second not in cells):
            bad.append(row["row"])
        elif verdict not in ("WRONG", "RIGHT BY LUCK", "STRUCK", "NOT REACHED BY A VALID PROGRAM", "NOT ESTABLISHED"):
            bad.append(row["row"])
        elif verdict == "WRONG" and row["row"] not in known.get(first, set()):
            bad.append(row["row"])
        elif verdict == "RIGHT BY LUCK" and (first in known or row["row"] not in known.get(second, set())):
            bad.append(row["row"])
        elif verdict == "STRUCK" and (first in known or ".scala:" not in row["evidence"]):
            bad.append(row["row"])
        elif verdict == "NOT ESTABLISHED" and not row["evidence"].startswith("not established:"):
            bad.append(row["row"])
    print("inconsistent witnesses:", bad)
    unresolved = [row["row"] for row in rows if row["verdict"] == "NOT ESTABLISHED"]
    if unresolved:
        print("unresolved:", *unresolved)
    duplicates = len(set(actual)) != len(actual) or len(set(expected)) != len(expected)
    if duplicates:
        print("duplicate audit row")
    return int(bool(not expected or missing or extra or duplicates or bad))


if __name__ == "__main__":
    raise SystemExit(main())
