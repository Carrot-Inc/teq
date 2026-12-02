"""explain.py <dir> <node> [<target>]: the shortest call path node -> target and target -> node (edges.tsv, the
references resolved), with each edge's caller line. The target defaults to TypeComparer.recur@255."""
import collections, csv, sys
d, a = sys.argv[1], sys.argv[2]
b = sys.argv[3] if len(sys.argv) > 3 else "TypeComparer.recur@255"
succ = collections.defaultdict(list)
for e in csv.DictReader(open(f"{d}/edges.tsv"), delimiter="\t"):
    if not e["kind"].endswith("-AMBIGUOUS"):
        succ[e["caller"]].append((e["callee"], f"{e['caller_file'].split('/')[-1][:-6]}:{e['caller_line']}"))
def path(x, y):
    prev = {x: None}; q = collections.deque([x])
    while q:
        v = q.popleft()
        if v == y: break
        for w, at in succ[v]:
            if w not in prev: prev[w] = (v, at); q.append(w)
    if y not in prev: return None
    out, v = [], y
    while prev[v]: p, at = prev[v]; out.append(f"{v.split('@')[0].split('.')[-1]}({at})"); v = p
    return " <- ".join(out)
print("to:  ", path(a, b)); print("from:", path(b, a))
