"""The cells of this table that other documents name: named.tsv, read closed against the inventory and scalac's
record. A named cell is in every sample."""
import csv
from pathlib import Path

HEADER = ("name", "cell")


def lines(suite):
    with (Path(suite) / "named.tsv").open(newline="") as source:
        rows = list(csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE))
    if not rows or tuple(rows[0]) != HEADER:
        raise ValueError(f"named.tsv: expected the columns {HEADER}")
    if len(rows) == 1:
        raise ValueError("named.tsv: no cell is named")
    names = [row[0] for row in rows[1:] if len(row) == 2 and all(row)]
    if len(names) != len(rows) - 1 or len(set(names)) != len(names):
        raise ValueError("named.tsv: a malformed line or a name twice")
    return dict(rows[1:])


def read(suite, cells, oracle):
    """Each name's cell: one the table generates and scalac builds."""
    named = lines(suite)
    for name, cell in named.items():
        if cell not in cells:
            raise ValueError(f"named.tsv: the table has no cell {cell} for {name}")
        if oracle[cell]["build"] != "built":
            raise ValueError(f"named.tsv: scalac's record of {cell} is not a built program")
    return named
