"""The closure and its strongly connected components, computed from nodes.tsv and edges.tsv (never by hand).

Usage: closure.py <dir with nodes.tsv, edges.tsv, ambiguous.tsv> [entries.tsv]
A node is in the closure when it touches the store or the handling's state (touch S or H, rule T of RULES.md), is an
entry (entries.tsv), or stands on a call path between two touching nodes (reachable from one, reaching another).
Writes closure.tsv, sccs.tsv and open-ambiguous.tsv (the ambiguous references whose resolution could change the
closure or a component: one of their candidates reaches a touching node) beside the inputs.
"""
import collections
import csv
import os
import sys


def tarjan(nodes, succ):
    index, low, on, stack, out = {}, {}, set(), [], []
    counter = [0]
    for root in sorted(nodes):
        if root in index:
            continue
        work = [(root, iter(sorted(succ.get(root, ()))))]
        index[root] = low[root] = counter[0]; counter[0] += 1
        stack.append(root); on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in nodes:
                    continue
                if w not in index:
                    index[w] = low[w] = counter[0]; counter[0] += 1
                    stack.append(w); on.add(w)
                    work.append((w, iter(sorted(succ.get(w, ())))))
                    advanced = True
                    break
                elif w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop(); on.discard(w); comp.append(w)
                    if w == v:
                        break
                out.append(sorted(comp))
    return out


def main():
    d = sys.argv[1]
    entries_path = sys.argv[2] if len(sys.argv) > 2 else None
    nodes = {r["node"]: r for r in csv.DictReader(open(os.path.join(d, "nodes.tsv")), delimiter="\t")}
    edges = list(csv.DictReader(open(os.path.join(d, "edges.tsv")), delimiter="\t"))
    succ, pred = collections.defaultdict(set), collections.defaultdict(set)
    for e in edges:
        if e["kind"].endswith("-AMBIGUOUS"):
            continue  # an unresolved reference never makes the closure; open-ambiguous.tsv lists the ones that could
        succ[e["caller"]].add(e["callee"])
        pred[e["callee"]].add(e["caller"])
    touch = {n for n, r in nodes.items() if set(r["touch"]) & {"S", "H"}}
    entries = set()
    if entries_path:
        for r in csv.DictReader((l for l in open(entries_path) if not l.startswith("#")), delimiter="\t"):
            if r["kind"] == "file":
                got = {n for n, x in nodes.items() if x["file"] == r["value"]}
            else:
                got = {r["value"]} if r["value"] in nodes else set()
            if not got:
                sys.exit(f"entry {r['kind']} {r['value']} names no node")
            entries |= got

    def reach(start, nxt):
        seen, todo = set(start), list(start)
        while todo:
            v = todo.pop()
            for w in nxt.get(v, ()):
                if w not in seen:
                    seen.add(w); todo.append(w)
        return seen

    down = reach(touch | entries, succ)      # reachable from a touching node or an entry
    up = reach(touch, pred)                  # reaching a touching node
    closure = touch | entries | (down & up)
    sub = {v: {w for w in succ.get(v, ()) if w in closure} for v in closure}
    comps = tarjan(closure, sub)
    comp_of = {v: i for i, c in enumerate(comps) for v in c}
    # components in reverse topological order from tarjan; number them so callees come first
    with open(os.path.join(d, "closure.tsv"), "w") as fh:
        fh.write("node\tfile\tline\twhy\tcomponent\n")
        for v in sorted(closure, key=lambda v: (nodes[v]["file"], int(nodes[v]["line"]))):
            why = ",".join(x for x, c in (("touch", v in touch), ("entry", v in entries),
                                          ("between", v in down and v in up and v not in touch)) if c)
            fh.write(f"{v}\t{nodes[v]['file']}\t{nodes[v]['line']}\t{why}\tK{comp_of[v]}\n")
    with open(os.path.join(d, "sccs.tsv"), "w") as fh:
        fh.write("component\tsize\tcalls_components\tmembers\n")
        for i, c in enumerate(comps):
            outs = sorted({comp_of[w] for v in c for w in sub[v] if comp_of[w] != i})
            fh.write(f"K{i}\t{len(c)}\t{','.join('K%d' % o for o in outs) or '-'}\t{' '.join(c)}\n")
    amb = list(csv.DictReader(open(os.path.join(d, "ambiguous.tsv")), delimiter="\t"))
    open_rows = []
    for r in amb:
        cands = r["candidates"].split(",")
        if any(c in up for c in cands):
            open_rows.append(r)
    with open(os.path.join(d, "open-ambiguous.tsv"), "w") as fh:
        fh.write("caller\tfile\tline\tname\tcandidates\n")
        for r in open_rows:
            fh.write("\t".join(r[k] for k in ("caller", "file", "line", "name", "candidates")) + "\n")
    sizes = sorted((len(c) for c in comps), reverse=True)
    print(f"closure {len(closure)} of {len(nodes)} nodes ({len(touch)} touching, {len(entries)} entries); "
          f"{len(comps)} components, largest {sizes[:6]}; {len(open_rows)} of {len(amb)} ambiguous references open")


if __name__ == "__main__":
    main()
