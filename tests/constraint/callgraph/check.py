"""The map's own check of U1's placement (landing.tsv), run by run.sh after landing.py; with --self-test, its plants.

Usage: check.py <dir>            exit 1 naming every failure
       check.py --self-test <dir> each plant on a copy of <dir> must turn the check red, the copy unplanted green

The classes of failure:
- core: a member of the core component (U1's largest) placed anywhere but `cycle`;
- abstract: an abstract declaration with no implementation in implementations.tsv placed ahead of the switch;
- unresolved: a declaration with no implementation beyond the extractor's known limit (KNOWN_UNRESOLVED, RULES.md);
- relation: a call of an abstract declaration whose site reaches not each of its implementations, by dispatch or by
  a direct edge (the relation implementations.tsv writes whole and the calls must agree with);
- self type: the calls the class body makes through its self type, which must be edges and must place their callers
  in or above the core: GadtState.addToConstraint (GadtConstraint 226) to ConstraintHandling.addToConstraint (789),
  GadtState.approximation (265) to ConstraintHandling.approximation (576), both through `this: ConstraintHandling =>`
  (GadtConstraint 169).
"""
import collections
import csv
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SELF_TYPE_CALLS = [
    ("GadtState.addToConstraint@184", "ConstraintHandling.addToConstraint@789", "226"),
    ("GadtState.approximation@264", "ConstraintHandling.approximation@576", "265"),
]
SELF_TYPE_CALLERS = ["GadtState.addToConstraint@183", "GadtState.addToConstraint@184", "GadtState.approximation@264"]
# The extractor's known limit (RULES.md): members of anonymous class instances are not read as implementations. These
# three declarations, implemented only by OrderingConstraint's lens instances (101-122), are the ones it leaves
# unresolved; any other unresolved declaration fails the check.
KNOWN_UNRESOLVED = {"OrderingConstraint$.ConstraintLens.entries@49", "OrderingConstraint$.ConstraintLens.updateEntries@50",
                    "OrderingConstraint$.ConstraintLens.initial@51"}


def tsv(path):
    return list(csv.DictReader((l for l in open(path) if not l.startswith("#")), delimiter="\t"))


def check(d):
    fails = []
    land = {r["node"]: r for r in tsv(os.path.join(d, "landing.tsv"))}
    nodes = {r["node"]: r for r in tsv(os.path.join(d, "nodes.tsv"))}
    impls = {r["declaration"]: [] if r["implementations"] == "-" else r["implementations"].split(",")
             for r in tsv(os.path.join(d, "implementations.tsv"))}
    edges = tsv(os.path.join(d, "edges.tsv"))
    if not land:
        return ["landing.tsv holds no definition"]
    size = collections.Counter(r["component"] for r in land.values())
    core = size.most_common(1)[0][0]
    for n, r in land.items():
        if r["component"] == core and r["position"] != "cycle":
            fails.append(f"core: {n} is in the core component {core} and placed {r['position']}")
        if nodes.get(n, {}).get("abstract") == "yes":
            if n not in impls:
                fails.append(f"abstract: {n} has no row in implementations.tsv")
            elif not impls[n] and r["landing"] not in ("switch",):
                fails.append(f"abstract: {n} has no implementation and is placed {r['landing']}")
    for n, im in impls.items():
        if not im and n not in KNOWN_UNRESOLVED:
            fails.append(f"unresolved: {n} has no implementation and is not one of the extractor's known limit")
    # What each call site reaches, by any kind of edge: a site that calls an abstract declaration reaches each of its
    # implementations, by dispatch or by a direct edge of the same site.
    reached = collections.defaultdict(set)
    calls = collections.defaultdict(set)
    for e in edges:
        reached[(e["caller"], e["caller_line"])].add(e["callee"])
        if e["callee"] in impls and not e["kind"].startswith("dispatch"):
            calls[e["callee"]].add((e["caller"], e["caller_line"]))
    for decl, sites in sorted(calls.items()):
        for site in sorted(sites):
            missing = [m for m in impls[decl] if m not in reached[site]]
            if missing:
                fails.append(f"relation: {site[0]} (line {site[1]}) calls {decl} without a dispatch edge to "
                             + ", ".join(missing))
    have = {(e["caller"], e["callee"], e["caller_line"]) for e in edges}
    for caller, callee, line in SELF_TYPE_CALLS:
        if (caller, callee, line) not in have:
            fails.append(f"self type: no edge {caller} -> {callee} at GadtConstraint {line}")
    for n in SELF_TYPE_CALLERS:
        if n in land and land[n]["position"] == "below":
            fails.append(f"self type: {n} is placed below the core")
    return fails


def plant(d, kind):
    """One planted fault of `kind` in the copy `d`."""
    def rewrite(name, fn):
        p = os.path.join(d, name)
        lines = open(p).read().split("\n")
        open(p, "w").write("\n".join(fn(lines)))
    if kind == "relation: Constraint.replace's dispatch records deleted":
        rewrite("edges.tsv", lambda ls: [l for l in ls if not (l.split("\t")[4:5] == ["dispatch-abstract"]
                                                               and l.endswith("implements Constraint.replace"))])
    elif kind == "core: a core member placed below":
        def f(ls):
            head = ls[0].split("\t")
            pi, ci = head.index("position"), head.index("component")
            size = collections.Counter(l.split("\t")[ci] for l in ls[1:] if l)
            core = size.most_common(1)[0][0]
            for k, l in enumerate(ls[1:], 1):
                c = l.split("\t")
                if c[ci] == core:
                    c[pi] = "below"
                    ls[k] = "\t".join(c)
                    break
            return ls
        rewrite("landing.tsv", f)
    elif kind == "abstract: an unmatched declaration placed ahead":
        def f(ls):
            head = ls[0].split("\t")
            li = head.index("landing")
            for k, l in enumerate(ls[1:], 1):
                c = l.split("\t")
                if c[0] == "Constraint.replace@118":
                    c[li] = "ahead by position"
                    ls[k] = "\t".join(c)
            return ls
        rewrite("landing.tsv", f)
        rewrite("implementations.tsv", lambda ls: [("\t".join(l.split("\t")[:3] + ["-"]) if l.startswith("Constraint.replace@118\t") else l) for l in ls])
    elif kind == "unresolved: a fourth declaration without an implementation":
        rewrite("implementations.tsv", lambda ls: [("\t".join(l.split("\t")[:3] + ["-"]) if l.startswith("Constraint.contains@22\t") else l) for l in ls])
    elif kind == "self type: the call at GadtConstraint 226 missing":
        rewrite("edges.tsv", lambda ls: [l for l in ls if not (l.startswith("GadtState.addToConstraint@184\tConstraintHandling.addToConstraint@789\t"))])
    else:
        raise SystemExit(f"check: no plant {kind}")


PLANTS = ["relation: Constraint.replace's dispatch records deleted", "core: a core member placed below",
          "abstract: an unmatched declaration placed ahead", "unresolved: a fourth declaration without an implementation",
          "self type: the call at GadtConstraint 226 missing"]


def self_test(d):
    status, red = 0, collections.Counter()
    base = tempfile.mkdtemp(prefix="check-self-test.", dir=os.environ.get("TMPDIR"))
    try:
        ctl = os.path.join(base, "control")
        shutil.copytree(d, ctl)
        if check(ctl):
            print("check self-test: the unplanted copy is red: " + "; ".join(check(ctl)[:3]))
            status = 1
        for k, kind in enumerate(PLANTS):
            c = os.path.join(base, f"plant{k}")
            shutil.copytree(d, c)
            plant(c, kind)
            got = check(c)
            if got:
                red[kind.split(":")[0]] += 1
            else:
                print(f"check self-test: the plant ({kind}) stays green")
                status = 1
    finally:
        shutil.rmtree(base)
    print("check self-test: " + ", ".join(f"{k} {v} red" for k, v in sorted(red.items()))
          + f", the control {'green' if status == 0 else 'RED'}")
    return status


def main():
    if sys.argv[1:2] == ["--self-test"]:
        sys.exit(self_test(sys.argv[2]))
    fails = check(sys.argv[1])
    for f in fails:
        print(f)
    print(f"check: {len(fails)} failures")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
