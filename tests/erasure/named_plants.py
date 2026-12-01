"""Change one line of the two tables that name cells and read them as the suite's runs do."""
import json
from pathlib import Path

KINDS = ("named tables as they are", "named cell outside the inventory", "named field outside the record",
         "named probe in no line", "port value not the record's", "port family short of its positions",
         "port line twice", "empty named table")


def plants(root):
    from generate import cases
    from named import Named
    import row_cases
    from run import HERE, payload

    root.mkdir()
    inventory = {case[0] for case in (*cases(), *row_cases.cases())}
    with (HERE / "scalac.jsonl").open() as source:
        next(source)
        record = {row.pop("id"): payload(row) for row in map(json.loads, source)}
    tables = {name: (HERE / name).read_text().splitlines() for name in ("named.tsv", "port-cells.tsv")}
    Named(HERE, inventory, record)
    print("control named tables as they are: read")
    yield KINDS[0]

    def fields(name, index):
        return tables[name][index].split("\t")

    probe = next((line for line in tables["named.tsv"][1:] if line.split("\t")[1].startswith("named-")), None)
    covered = next((line for line in tables["port-cells.tsv"][1:] if line.split("\t")[7] != "cell"), None)
    if probe is None or covered is None:
        raise ValueError("the tables name no probe or no family by its positions: two plants have no control")
    value = fields("port-cells.tsv", 1)[4]
    changes = (
        (KINDS[1], "named.tsv", lambda lines: [lines[0], "\t".join(["x", "no-such-cell", "members"]), *lines[1:]],
         "the suite has no cell no-such-cell"),
        (KINDS[2], "named.tsv", lambda lines: [lines[0], "\t".join([*fields("named.tsv", 1)[:2], "nothing"]), *lines[2:]],
         "has no nothing"),
        (KINDS[3], "named.tsv", lambda lines: [line for line in lines if line.split("\t")[1] != probe.split("\t")[1]],
         "no line names the probes"),
        (KINDS[4], "port-cells.tsv",
         lambda lines: [lines[0], "\t".join([*fields("port-cells.tsv", 1)[:4], "J" if value != "J" else "I",
                                             *fields("port-cells.tsv", 1)[5:]]), *lines[2:]],
         "scalac's record of"),
        (KINDS[5], "port-cells.tsv",
         lambda lines: [line for line in lines if line.split("\t")[0] != covered.split("\t")[0]],
         "is not its form at the positions"),
        (KINDS[6], "port-cells.tsv", lambda lines: [*lines, lines[1]], "duplicate or malformed line"),
        (KINDS[7], "named.tsv", lambda lines: lines[:1], "no cell is named"),
    )
    for kind, name, change, reason in changes:
        directory = root / kind
        directory.mkdir()
        for other, lines in tables.items():
            (directory / other).write_text("\n".join(change(lines) if other == name else lines) + "\n")
        try:
            Named(directory, inventory, record)
        except ValueError as error:
            if reason not in str(error):
                raise ValueError(f"{kind}: refused for another reason: {error}") from error
        else:
            raise ValueError(f"{kind}: the changed table was read")
        print(f"plant {kind}: refused")
        yield kind
