"""The cells of this table that other documents name, read closed against the inventory and scalac's record.

named.tsv: a name, the cell that carries it and the field of the cell's record that holds what is named.
port-cells.tsv: the member slots at which the erasure port's own answer was measured not to be scalac's: the cell,
the member by its role and name, the component of its descriptor, scalac's value there, the family, where dotty
3.8.4 decides it, and the family's extent: `cell`, or the positions of its generated form that it covers at every
array depth."""
import csv
from pathlib import Path
import re

NAMED_HEADER = ("name", "cell", "field")
PORT_HEADER = ("cell", "role", "member", "component", "scalac", "family", "dotty", "extent")
EXTENT = re.compile(r"cell|positions \d(?:,\d)*")
FORM = re.compile(r"e\d{3}(?=a\dp\d$)")


def table(path, header):
    with path.open(newline="") as source:
        rows = list(csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE))
    if not rows or tuple(rows[0]) != header:
        raise ValueError(f"{path.name}: expected the columns {header}")
    if len(rows) == 1:
        raise ValueError(f"{path.name}: no cell is named")
    for row in rows[1:]:
        if len(row) != len(header) or not all(row):
            raise ValueError(f"{path.name}: malformed line {row}")
    return [dict(zip(header, row)) for row in rows[1:]]


def types(descriptor):
    """A method descriptor's parameter types and its result."""
    found = re.fullmatch(r"\(((?:\[*(?:[BCDFIJSZ]|L[^;]+;))*)\)(\[*(?:[BCDFIJSVZ]|L[^;]+;))", descriptor)
    if not found:
        raise ValueError(f"not a method descriptor: {descriptor}")
    return re.findall(r"\[*(?:[BCDFIJSZ]|L[^;]+;)", found[1]), found[2]


def component(descriptor, part):
    if part == "field":
        if descriptor.startswith("("):
            raise ValueError(f"a field component of the method descriptor {descriptor}")
        return descriptor
    parameters, result = types(descriptor)
    if part == "result":
        return result
    index = re.fullmatch(r"param\[(\d+)\]", part)
    if not index or int(index[1]) >= len(parameters):
        raise ValueError(f"no component {part} in {descriptor}")
    return parameters[int(index[1])]


def slot(row, line):
    """The component a port line names in a cell's row, or None where the row has no such member."""
    listed = row.get(line["role"])
    members = [m for m in listed if m["name"] == line["member"]] if isinstance(listed, list) else []
    if len(members) != 1:
        return None
    return component(members[0]["descriptor"], line["component"])


def cells(suite):
    """The cells the two tables name, before either is read against a record."""
    return frozenset(line["cell"] for line in (*table(Path(suite) / "named.tsv", NAMED_HEADER),
                                               *table(Path(suite) / "port-cells.tsv", PORT_HEADER)))


class Named:
    def __init__(self, suite, inventory, record):
        """`inventory`: every cell of the suite; `record`: scalac's rows without their stages."""
        self.named = table(Path(suite) / "named.tsv", NAMED_HEADER)
        self.port = table(Path(suite) / "port-cells.tsv", PORT_HEADER)
        seen = set()
        for line in self.named:
            key = line["name"], line["cell"], line["field"]
            if key in seen:
                raise ValueError(f"named.tsv: duplicate line {key}")
            seen.add(key)
            row = self.row(line["cell"], inventory, record, "named.tsv")
            if line["field"] not in row:
                raise ValueError(f"named.tsv: scalac's record of {line['cell']} has no {line['field']}")
        orphans = sorted(cell for cell in inventory
                         if cell.startswith("named-") and cell not in {line["cell"] for line in self.named})
        if orphans:
            raise ValueError(f"named.tsv: no line names the probes {orphans}")
        seen = set()
        families = {}
        for line in self.port:
            key = line["cell"], line["role"], line["member"], line["component"]
            if key in seen or not EXTENT.fullmatch(line["extent"]):
                raise ValueError(f"port-cells.tsv: duplicate or malformed line {key}")
            seen.add(key)
            row = self.row(line["cell"], inventory, record, "port-cells.tsv")
            if slot(row, line) != line["scalac"]:
                raise ValueError(f"port-cells.tsv: scalac's record of {key} is {slot(row, line)}, not {line['scalac']}")
            dotty, extent = families.setdefault(line["family"], (line["dotty"], line["extent"]))
            if (dotty, extent) != (line["dotty"], line["extent"]):
                raise ValueError(f"port-cells.tsv: the family {line['family']} names two rules or two extents")
        # A family that covers positions of its generated form names every cell the inventory has at them.
        for family, (_, extent) in families.items():
            cells = {line["cell"] for line in self.port if line["family"] == family}
            if extent != "cell":
                forms = {FORM.match(cell)[0] if FORM.match(cell) else None for cell in cells}
                if None in forms or len(forms) != 1:
                    raise ValueError(f"port-cells.tsv: the family {family} is not one generated form")
                positions = extent.split()[1].split(",")
                whole = {cell for cell in inventory
                         if FORM.match(cell) and FORM.match(cell)[0] in forms and cell[-1] in positions}
                if cells != whole:
                    raise ValueError(f"port-cells.tsv: the family {family} is not its form at the positions "
                                     f"{extent.split()[1]}: {sorted(whole ^ cells)}")

    @staticmethod
    def row(cell, inventory, record, name):
        if cell not in inventory:
            raise ValueError(f"{name}: the suite has no cell {cell}")
        row = record[cell]
        if "no_oracle" in row or row.get("build") != "built":
            raise ValueError(f"{name}: scalac's record of {cell} is not a built program")
        return row

    def report(self, record, rows):
        """Two lines over the cells a run measured: how many named cells and port slots read as scalac's today."""
        lines = []
        named = [line for line in self.named if line["cell"] in rows]
        equal = sorted({line["name"] + " " + line["cell"] for line in named
                        if rows[line["cell"]].get(line["field"]) == record[line["cell"]][line["field"]]})
        lines.append(f"named cells {len({line['cell'] for line in named})} of {len({line['cell'] for line in self.named})}: "
                     f"as scalac today {len(equal)}" + (f" ({', '.join(equal)})" if equal else ""))
        port = [line for line in self.port if line["cell"] in rows]
        right = [line for line in port if slot(rows[line["cell"]], line) == line["scalac"]]
        cells = {line["cell"] for line in port}
        listed = {line["cell"] for line in port} - {line["cell"] for line in right
                                                    if all(other in right for other in port if other["cell"] == line["cell"])}
        lines.append(f"port cells {len(cells)} of {len({line['cell'] for line in self.port})} ({len(port)} slots): "
                     f"listed today {len(listed)}, as scalac {len(cells) - len(listed)}")
        return lines
