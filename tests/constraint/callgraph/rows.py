"""rows.py <dir>: every definition overlapping a row's cited range (rows.tsv), with its landing unit (node-units.tsv)
or, outside the closure, its place (universe or none). Writes rows-units.tsv; prints each row's units."""
import collections, csv, os, sys
d = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
nodes = {r["node"]: r for r in csv.DictReader(open(os.path.join(d, "nodes.tsv")), delimiter="\t")}
units = {r["node"]: r["unit"] for r in csv.DictReader(open(os.path.join(d, "node-units.tsv")), delimiter="\t")}
owned = {r["node"]: r["unit"] for r in csv.DictReader(open(os.path.join(d, "owned-outside.tsv")), delimiter="\t")}
rows = list(csv.DictReader((l for l in open(os.path.join(here, "rows.tsv")) if not l.startswith("#")), delimiter="\t"))
with open(os.path.join(d, "rows-units.tsv"), "w") as fh:
    fh.write("row\tnode\tfile\tline\tunit\n")
    for r in rows:
        got = collections.Counter()
        for part in r["ranges"].split(";"):
            f, spans = part.split(":")
            for span in spans.split(","):
                a, b = map(int, span.split("-"))
                hits = [n for n, x in nodes.items() if x["file"] == f and int(x["line"]) <= b and int(x["end"]) >= a]
                # the definitions declared inside the range; where none is, the innermost one holding it
                inner = sorted((n for n in hits if a <= int(nodes[n]["line"]) <= b), key=lambda n: int(nodes[n]["line"]))
                if not inner and hits:
                    inner = [max(hits, key=lambda n: int(nodes[n]["line"]))]
                if not inner:
                    fh.write(f"{r['row']}\t-\t{f}\t{a}-{b}\t(no definition: fields or the class body)\n")
                    got["(fields)"] += 1
                for n in inner:
                    u = units.get(n) or (f"{owned[n]} (rule O)" if n in owned else "outside the closure, no owner")
                    got[u] += 1
                    fh.write(f"{r['row']}\t{n}\t{f}\t{nodes[n]['line']}\t{u}\n")
        print(f"{r['row']:>26} {r['label'][:60]:60} " + ", ".join(f"{u} x{c}" for u, c in got.most_common()))
