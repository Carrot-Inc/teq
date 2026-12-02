"""Join an audit TSV to the suite's row verdicts, retaining every ending row."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from fixtures import HERE

FIELDS = ["id", "landing", "verdict", "fixtures", "uses", "evidence"]


# The audit ending IDs are the input domain of rows.tsv.
ENDINGS = {
    "2": "j3-75".split(),
    "4": "cal-20 cal-24 cal-25 cal-26 cal-27 cal-50 cal-70 s43-39 s43-40 s43-41 s43-53 s43-54 s43-115 s43-126".split(),
    "5": "cal-1 cal-21 cal-22 cal-29 cal-30 cal-31 cal-32 cal-34 cal-35 cal-36 cal-37 cal-38 cal-39 cal-40 cal-49 cal-57 cal-66 j3-24 s31-12 s43-16".split(),
    "6": "j1-64 j1-65 j1-72 j1-73 j1-74 j2-5 j2-6 j2-15 j2-16 j2-17 j2-18 j2-19 j2-20 j2-27".split(),
}


def verdicts(suite=HERE):
    with (suite / "rows.tsv").open() as f:
        reader = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        if reader.fieldnames != FIELDS:
            raise ValueError("malformed audit header")
        rows = list(reader)
    ids = {row["id"]: row["landing"] for row in rows}
    if len(ids) != len(rows):
        raise ValueError("duplicate audit ending")
    if ids != {key: group for group, keys in ENDINGS.items() for key in keys}:
        raise ValueError("missing, unknown or misplaced audit ending")
    for row in rows:
        if not all(isinstance(row[k], str) and row[k] for k in FIELDS) or None in row:
            raise ValueError(f"malformed audit row {row}")
        uses = json.loads(row["uses"])
        fixtures = set(row["fixtures"].split(","))
        if not isinstance(uses, list) or len(uses) != len(set(map(json.dumps, uses))):
            raise ValueError(f"malformed or duplicate audit uses for {row['id']}")
        for fixture, product, method, index, kind in uses:
            if fixture not in fixtures or product not in {"scalac", "teq", "over-teq"} or len(method) != 3:
                raise ValueError(f"unknown audit use for {row['id']}")
        if row["verdict"] == "not established" and not row["evidence"].startswith("not established: "):
            raise ValueError(f"missing audit discriminator for {row['id']}")
        if row["verdict"] not in {"WRONG", "RIGHT BY LUCK", "NOT REACHED BY A VALID PROGRAM", "not established"}:
            raise ValueError(f"unknown verdict for {row['id']}")
        if row["verdict"] == "WRONG" and not uses:
            raise ValueError(f"no observed difference for {row['id']}")
    return rows


def annotate(lines, names):
    links = {}
    for row in verdicts():
        for fixture, product, method, index, kind in json.loads(row["uses"]):
            if fixture in names:
                key = (fixture, product, json.dumps(method, separators=(",", ":")), index, kind)
                links.setdefault(key, []).append(row["id"])
    tagged, seen = set(), set()
    for line in lines:
        key = tuple(line.split("\t", 5)[:5])
        seen.add(key)
        tagged.add(line + "\t" + (",".join(links.get(key, [])) or "-"))
    return tagged, links.keys() - seen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audit", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    with args.audit.open() as source:
        audit = list(csv.DictReader(source, delimiter="\t"))
    proposed = sum(r["class"] in {"G", "C"} and "no cell yet" in r["cell or discriminator"] for r in audit)
    ending = {}
    overlap = 0
    for r in audit:
        landing = re.match(r"ENDS in landing (\d+)\b", r["outcome"])
        if landing:
            key = f'{r["report"]}-{r["row"]}'
            if key in ending:
                raise ValueError(f"duplicate audit row {key}")
            ending[key] = landing[1]
            overlap += r["class"] in {"G", "C"} and "no cell yet" in r["cell or discriminator"]
    path = HERE / "rows.tsv"
    rows = {r["id"]: r for r in verdicts()}
    one_side = sorted(rows.keys() ^ ending.keys())
    if one_side or any(ending[k] != row["landing"] for k, row in rows.items()):
        raise ValueError(f"audit endings differ: one-sided ids {one_side}")
    if args.write:
        with path.open("w") as out:
            writer = csv.DictWriter(out, fieldnames=FIELDS, delimiter="\t", lineterminator="\n",
                                    quoting=csv.QUOTE_NONE, quotechar=None)
            writer.writeheader()
            writer.writerows(rows[key] for key in ending)
    print(f"{proposed} proposed G/C rows without a cell in the audit, {overlap} of those end here")
    for landing in sorted(set(ending.values())):
        ids = [k for k, v in ending.items() if v == landing]
        print(f"landing {landing} ({len(ids)}): {' '.join(ids)}")
    print("one-sided ids:", ", ".join(one_side) or "none")
    print("row verdicts:", dict(Counter(row["verdict"] for row in rows.values())))


if __name__ == "__main__":
    main()
