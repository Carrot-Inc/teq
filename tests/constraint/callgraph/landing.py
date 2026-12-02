"""The core unit's definitions placed for its landing: what can be prepared ahead and what is the switch (the programme's
C0: U1 lands whole, so everything that can be prepared lands ahead as parts that change no
behaviour and are proved by equality, and the switch of the core cycle is one landing with the suite's cells).

Usage: landing.py <dir with nodes.tsv, edges.tsv, closure.tsv, node-units.tsv, rows-units.tsv> (rust-map.tsv is read
beside this script, the tree's)
Writes landing.tsv, one row per definition of U1, and prints the counts. By the map's own facts alone:
- position: `cycle`, a member of U1's largest component (the core cycle); `reaches`, outside it and reaching it by the
  universe's calls; `below`, reaching it by none. An abstract declaration has no calls of its own (a call to it reaches
  its implementations by dispatch, RULES.md): it takes the furthest position of its implementations, read from
  implementations.tsv (the relation extract.py writes whole); `unresolved` where none is found, landing at the switch,
  never ahead. A member of the core component placed anywhere but `cycle` fails the run.
- store: the store class it belongs to (units.py's STORE_CLASSES, the classes rule M2 keeps together), or `-`.
- landing: `interface ahead`, in or reaching the cycle and a store class's definition or one of the typer state's commit
  and merge (units.py's cut of that name): its interface lands ahead with master's semantics behind it, its semantics
  at the switch; `switch`, any other definition in or reaching the cycle; `ahead by position`, below the cycle: it can
  land ahead where teq has its counterpart to replace, by that replacement's equality proof, and where teq has none it
  lands with its first caller (the switch, where only the cycle calls it). Which it is, is the counterpart's status.
- rows and teq: the programme's rows the definition's lines fall in (rows-units.tsv) and, for each, teq's
  implementation as rust-map.tsv names it; `-` where no row holds the definition.
A position is no claim of equality with master: a definition lands ahead only with its equality proof, and one whose
proof fails moves to the switch.
"""
import collections
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from units import CUTS, STORE_CLASSES  # noqa: E402

RANK = {"below": 0, "reaches": 1, "cycle": 2}  # `unresolved`: an abstract declaration with no implementation found


def tsv(path):
    return list(csv.DictReader((l for l in open(path) if not l.startswith("#")), delimiter="\t"))


def main():
    d = sys.argv[1]
    nodes = {r["node"]: r for r in tsv(os.path.join(d, "nodes.tsv"))}
    clos = {r["node"]: r for r in tsv(os.path.join(d, "closure.tsv"))}
    nu = {r["node"]: r for r in tsv(os.path.join(d, "node-units.tsv"))}
    u1 = sorted((n for n, r in nu.items() if r["unit"] == "U1"), key=lambda n: (nodes[n]["file"], int(nodes[n]["line"])))
    size = collections.Counter(nu[n]["component"] for n in u1)
    core_comp = size.most_common(1)[0][0]
    core = {n for n in u1 if nu[n]["component"] == core_comp}
    # The calls of the whole universe, so that an implementation outside the closure is placed by what it calls too.
    succ = collections.defaultdict(set)
    for e in tsv(os.path.join(d, "edges.tsv")):
        if not e["kind"].endswith("-AMBIGUOUS"):
            succ[e["caller"]].add(e["callee"])
    # Every abstract declaration's implementations, written whole by extract.py (implementations.tsv), never inferred
    # from the calls that happen to reach them.
    impls = {r["declaration"]: [] if r["implementations"] == "-" else r["implementations"].split(",")
             for r in tsv(os.path.join(d, "implementations.tsv"))}

    def reaches(s):
        seen, todo = {s}, [s]
        while todo:
            v = todo.pop()
            for w in succ[v]:
                if w in core:
                    return True
                if w not in seen:
                    seen.add(w)
                    todo.append(w)
        return False

    def own_position(n):
        return "cycle" if n in core else "reaches" if reaches(n) else "below"
    position, by = {}, {}
    for n in u1:
        if nodes[n]["abstract"] == "yes":
            if n not in impls:
                sys.exit(f"landing: {n} is abstract in nodes.tsv and has no row in implementations.tsv")
            im = impls[n]
            by[n] = im
            # A declaration whose implementation is not found is unresolved: placed at the switch, never ahead.
            position[n] = max((own_position(m) for m in im), key=RANK.get) if im else "unresolved"
        else:
            position[n] = own_position(n)
    wrong = [n for n in core if position[n] != "cycle"]
    if wrong:
        sys.exit("landing: members of the core component placed outside the cycle: " + ", ".join(wrong))

    state_cut = next(pred for label, pred in CUTS if label.startswith("the typer state's commit and merge"))

    def store(n):
        head = n.split("@")[0].split(".")
        for label, classes in STORE_CLASSES:
            if len(head) >= 2 and head[0].rstrip("$") in classes:
                return label
        return "typer state (commit and merge)" if state_cut(n, nodes[n]) else "-"
    rows = collections.defaultdict(list)
    for r in tsv(os.path.join(d, "rows-units.tsv")):
        if r["node"] != "-" and r["row"] not in rows[r["node"]]:
            rows[r["node"]].append(r["row"])
    here = os.path.dirname(os.path.abspath(__file__))
    teq = {r["row"]: r["teq today (file:line at 1338326ca)"] for r in tsv(os.path.join(here, "rust-map.tsv"))}
    out = []
    for n in u1:
        s = store(n)
        land = ("switch" if position[n] == "unresolved" else "ahead by position" if position[n] == "below"
                else "interface ahead" if s != "-" else "switch")
        rs = rows.get(n, [])
        out.append((n, nodes[n]["file"], nodes[n]["line"], nu[n]["component"], position[n],
                    ",".join(by.get(n, [])) or "-", s, land, ",".join(rs) or "-",
                    " | ".join(f"row {r}: {teq[r]}" for r in rs if r in teq) or "-"))
    with open(os.path.join(d, "landing.tsv"), "w") as fh:
        fh.write("node\tfile\tline\tcomponent\tposition\timplementations\tstore\tlanding\trows\tteq (rust-map.tsv)\n")
        for r in out:
            fh.write("\t".join(r) + "\n")
    print(f"U1: {len(u1)} definitions; the core cycle {core_comp} holds {len(core)}")
    for key, col in (("position", 4), ("landing", 7)):
        c = collections.Counter(r[col] for r in out)
        print(f"  by {key}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: -kv[1])))
    c = collections.Counter((r[7], r[1]) for r in out)
    for land in ("ahead by position", "interface ahead", "switch"):
        print(f"  {land}: " + "; ".join(f"{f} {v}" for (l, f), v in sorted(c.items(), key=lambda kv: -kv[1]) if l == land))
    print(f"  with a programme row: {sum(1 for r in out if r[8] != '-')}; without: {sum(1 for r in out if r[8] == '-')}")


if __name__ == "__main__":
    main()
