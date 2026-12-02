"""Landing units from the closure's components, by the merge rules M1 and M2 (RULES.md), computed, never by hand.

Usage: units.py <dir with nodes.tsv, edges.tsv, closure.tsv, sccs.tsv>
M0: a unit is a component or a union of components (a component is never split).
M1: components naming one variable of the handling's or the comparer's state (nodes.tsv's state_vars, read or
    written) cannot land apart: the flag cannot land apart from the writers it governs.
M3: units that call each other after M1 and M2 cannot land apart (merged until the graph of units is acyclic).
M2: components holding members of one store class cannot land apart: the members read one representation. The store
    classes: Constraint with OrderingConstraint (the constraint), TyperState, GadtConstraint with GadtState and
    ProperGadtState (the GADT constraint).
Writes units.tsv (unit, size, components, calls_units, files) and node-units.tsv (node, unit), and prints the cut
analysis of the largest unit: its components' sizes once a named group of nodes is taken out (a question for the
programme's owner, never a split made here).
"""
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from closure import tarjan  # noqa: E402

STORE_CLASSES = [("constraint", {"Constraint", "OrderingConstraint"}), ("typer state", {"TyperState"}),
                 ("GADT constraint", {"GadtConstraint", "GadtState", "ProperGadtState"})]
CUTS = [
    ("the type layer's forwarders and operations (rule P nodes and core/Types.scala, TypeOps, TypeApplications)",
     lambda n, r: r["file"] in ("core/Types.scala", "core/TypeOps.scala", "core/TypeApplications.scala")),
    ("the prototypes' matching and argument typing (ProtoTypes' isMatchedBy, typedArgs, isCompatible)",
     lambda n, r: r["file"] == "typer/ProtoTypes.scala" and any(
         k in n for k in ("isMatchedBy", "typedArg", "isCompatible", "normalizedCompatible", "cacheTypedArg"))),
    ("match type reduction (MatchType.reduced, MatchReducer)",
     lambda n, r: n.startswith(("Types$.MatchType", "MatchReducer", "TypeComparer.reduceMatchWith",
                                "TypeComparer$.reduceMatchWith"))),
    ("the typer state's commit and merge (TyperState.commit, mergeConstraintWith, Contexts.withFreshTyperState)",
     lambda n, r: n.startswith(("TyperState.commit", "TyperState.mergeConstraintWith", "Contexts$.withFreshTyperState"))),
]


def main():
    d = sys.argv[1]
    nodes = {r["node"]: r for r in csv.DictReader(open(os.path.join(d, "nodes.tsv")), delimiter="\t")}
    clos = {r["node"]: r for r in csv.DictReader(open(os.path.join(d, "closure.tsv")), delimiter="\t")}
    comps = {r["component"]: r["members"].split() for r in csv.DictReader(open(os.path.join(d, "sccs.tsv")),
                                                                          delimiter="\t")}
    succ = collections.defaultdict(set)
    for e in csv.DictReader(open(os.path.join(d, "edges.tsv")), delimiter="\t"):
        if not e["kind"].endswith("-AMBIGUOUS") and e["caller"] in clos and e["callee"] in clos:
            succ[e["caller"]].add(e["callee"])
    parent = {k: k for k in comps}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b, key=lambda k: int(k[1:]))] = min(a, b, key=lambda k: int(k[1:]))

    why = collections.Counter()
    by_var, by_class = collections.defaultdict(set), collections.defaultdict(set)
    for n, r in clos.items():
        for v in nodes[n]["state_vars"].split(","):
            if v != "-":
                by_var[v.split(":")[0]].add(r["component"])
        cls = n.split("@")[0].split(".")
        for label, classes in STORE_CLASSES:
            if len(cls) >= 2 and cls[0].rstrip("$") in classes:
                by_class[label].add(r["component"])
    for v, cs in by_var.items():
        cs = sorted(cs)
        for c in cs[1:]:
            if find(c) != find(cs[0]):
                why[f"M1 {v}"] += 1
            union(cs[0], c)
    for label, cs in by_class.items():
        cs = sorted(cs)
        for c in cs[1:]:
            if find(c) != find(cs[0]):
                why[f"M2 {label}"] += 1
            union(cs[0], c)
    # M3: merged units that call each other form a cycle of units: they cannot land apart either (repeated until the
    # graph of units is acyclic).
    comp_of = {n: k for k, ns in comps.items() for n in ns}
    while True:
        ugraph = collections.defaultdict(set)
        for v, ws in succ.items():
            for w in ws:
                a, b = find(comp_of[v]), find(comp_of[w])
                if a != b:
                    ugraph[a].add(b)
        roots = {find(k) for k in comps}
        cyc = [c for c in tarjan(roots, ugraph) if len(c) > 1]
        if not cyc:
            break
        for c in cyc:
            why["M3 a cycle of units"] += len(c) - 1
            for k in c[1:]:
                union(c[0], k)
    units = collections.defaultdict(list)
    for k in comps:
        units[find(k)].append(k)
    members = {u: sorted(n for k in ks for n in comps[k]) for u, ks in units.items()}
    order = sorted(units, key=lambda u: (-len(members[u]), int(u[1:])))
    name = {u: f"U{i + 1}" for i, u in enumerate(order)}
    unit_of = {n: name[u] for u, ns in members.items() for n in ns}
    with open(os.path.join(d, "node-units.tsv"), "w") as fh:
        fh.write("node\tfile\tline\tunit\tcomponent\n")
        for n in sorted(clos, key=lambda n: (nodes[n]["file"], int(nodes[n]["line"]))):
            fh.write(f"{n}\t{nodes[n]['file']}\t{nodes[n]['line']}\t{unit_of[n]}\t{clos[n]['component']}\n")
    calls_of = {name[u]: {unit_of[w] for v in members[u] for w in succ[v] if unit_of[w] != name[u]} for u in order}
    callers_of = collections.defaultdict(set)
    for u, cs in calls_of.items():
        for c in cs:
            callers_of[c].add(u)

    def reach(s, rel):
        seen, todo = {s}, [s]
        while todo:
            v = todo.pop()
            for w in rel[v]:
                if w not in seen:
                    seen.add(w); todo.append(w)
        return seen - {s}
    above, below = reach("U1", callers_of), reach("U1", calls_of)
    entries = {r["node"] for r in csv.DictReader(open(os.path.join(d, "closure.tsv")), delimiter="\t")
               if "entry" in r["why"]}
    programme_files = {"core/ConstraintHandling.scala", "core/OrderingConstraint.scala", "core/Constraint.scala",
                       "core/TyperState.scala", "core/GadtConstraint.scala", "core/PatternTypeConstrainer.scala",
                       "core/TypeComparer.scala", "typer/Inferencing.scala", "typer/ProtoTypes.scala",
                       "core/Types.scala", "core/TypeOps.scala", "core/TypeApplications.scala"}

    def owner(u):
        """Rule O: U1 is the programme's core; a unit above it holding an entry or a definition of the programme's
        files is the programme's (its readers); one above it elsewhere is a consumer outside the programme; one below
        it lands with or before it; one apart is listed by its files."""
        un = name[u]
        ns = members[u]
        if un == "U1":
            return "the programme: the core unit"
        own = any(n in entries or nodes[n]["file"] in programme_files for n in ns)
        if un in above:
            return "the programme: a reader above U1" if own else "a consumer outside the programme"
        if un in below:
            return "the programme: below U1, lands with or before it" if own else "below U1, outside the programme"
        return "the programme: apart from U1" if own else "apart from U1, outside the programme"
    with open(os.path.join(d, "units.tsv"), "w") as fh:
        fh.write("unit\tsize\towner\tcomponents\tcalls_units\tfiles\tmembers\n")
        for u in order:
            ns = members[u]
            calls = sorted(calls_of[name[u]], key=lambda x: int(x[1:]))
            files = collections.Counter(nodes[n]["file"] for n in ns)
            shown = " ".join(ns) if len(ns) <= 40 else f"({len(ns)} definitions: node-units.tsv)"
            fh.write(f"{name[u]}\t{len(ns)}\t{owner(u)}\t{','.join(sorted(units[u], key=lambda k: int(k[1:])))}\t"
                     f"{','.join(calls) or '-'}\t{'; '.join(f'{f} {c}' for f, c in files.most_common())}\t{shown}\n")
    # Rule O: a definition of the universe outside the closure (no store access, on no path between two that touch
    # it) is owned by its nearest enclosing definition's unit where one is owned, else by its callers' where the owned
    # ones lie in one unit (several: the first, listed); repeated until nothing changes.
    callers = collections.defaultdict(set)
    for e in csv.DictReader(open(os.path.join(d, "edges.tsv")), delimiter="\t"):
        callers[e["callee"]].add(e["caller"])
    home = dict(unit_of)  # the closure's units, and rule O's owners as they are found
    found = {}
    changed = True
    while changed:
        changed = False
        for n in sorted(nodes, key=lambda n: (nodes[n]["file"], int(nodes[n]["line"]))):
            if n in home:
                continue
            ancestors = [m for m in home if nodes[m]["file"] == nodes[n]["file"] and n.split("@")[0].startswith(
                m.split("@")[0] + ".") and int(nodes[m]["line"]) < int(nodes[n]["line"]) <= int(nodes[m]["end"])]
            cu = sorted({home[c] for c in callers.get(n, ()) if c in home}, key=lambda x: int(x[1:]))
            if ancestors:
                enc = max(ancestors, key=lambda m: len(m.split("@")[0]))
                home[n], found[n] = home[enc], f"nested in {enc}"
            elif len(cu) == 1:
                home[n], found[n] = cu[0], "its callers' unit"
            elif cu:
                home[n], found[n] = cu[0], "called from several units: " + ",".join(cu) + "; owned by the first"
            else:
                continue
            changed = True
    owned = [(n, home[n], found[n]) for n in sorted(found, key=lambda n: (nodes[n]["file"], int(nodes[n]["line"])))]
    with open(os.path.join(d, "owned-outside.tsv"), "w") as fh:
        fh.write("node\tfile\tline\tunit\twhy\n")
        for n, u, reason in owned:
            fh.write(f"{n}\t{nodes[n]['file']}\t{nodes[n]['line']}\t{u}\t{reason}\n")
    big = order[0]
    print(f"{len(owned)} definitions outside the closure owned by rule O; "
          f"{sum(1 for n in nodes if n not in clos) - len(owned)} neither enclosed nor called by the closure")
    print(f"{len(units)} units from {len(comps)} components; merges: "
          + ", ".join(f"{k} x{v}" for k, v in sorted(why.items())))
    print(f"largest: {name[big]} with {len(members[big])} definitions; sizes {[len(members[u]) for u in order[:8]]}")
    bigset = set(members[big])
    for label, pred in CUTS:
        keep = {n for n in bigset if not pred(n, nodes[n])}
        sub = {v: {w for w in succ[v] if w in keep} for v in keep}
        cs = sorted((len(c) for c in tarjan(keep, sub)), reverse=True)
        print(f"  cut {label}: {len(bigset) - len(keep)} taken out, largest component left {cs[:5]}")
    keep = {n for n in bigset if not any(pred(n, nodes[n]) for _, pred in CUTS)}
    sub = {v: {w for w in succ[v] if w in keep} for v in keep}
    cs = sorted((len(c) for c in tarjan(keep, sub)), reverse=True)
    print(f"  all four cuts together: {len(bigset) - len(keep)} taken out, largest component left {cs[:5]}")


if __name__ == "__main__":
    main()
