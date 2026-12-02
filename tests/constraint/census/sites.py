"""sites.py <patch> <out dir> <input>...: each input's counted call sites of snapshot, rollback, set_aside and restore
classed by tests/constraint/ledger/state-calls.tsv (the class of master's call line: a probe's line is taken back to
master's through the counters patch's hunks), and a table of the counters per input."""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
classes = {}
with open(ROOT / "tests/constraint/ledger/state-calls.tsv") as fh:
    for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"):
        classes[(r["call"], r["file"], int(r["line"]))] = r["class"]
patch, out, inputs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
def to_master(file, line):
    """A probe line inside a hunk maps exactly (an added line to none); after a hunk it shifts by the hunk's net."""
    if (file, line) in exact:
        return exact[(file, line)]
    shift = 0
    for (new_end, old_end) in ends.get(file, []):
        if line >= new_end:
            shift = old_end - new_end
    return line + shift


exact, ends = {}, {}
cur = None
for text in patch.read_text().split("\n"):
    if text.startswith("+++ b/"):
        cur = text[6:]
    elif text.startswith("@@") and cur:
        old, new = map(int, re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", text).groups())
        ends.setdefault(cur, []).append([new, old])
    elif cur and cur in ends and text[:1] in ("+", "-", " ") and not text.startswith(("+++", "---")):
        e = ends[cur][-1]
        if text.startswith("+"):
            exact[(cur, e[0])] = None
            e[0] += 1
        elif text.startswith("-"):
            e[1] += 1
        else:
            exact[(cur, e[0])] = e[1]
            e[0] += 1
            e[1] += 1


status = 0
print("input\tcounters\tsnapshot by class\trollback by class\tset_aside by class\trestore by class")
for p in inputs:
    text = (out / f"{p}.txt").read_text()
    m = re.search(r"^teq constraint counters: (.*)$", text, re.M)
    by = {op: Counter() for op in ("snapshot", "rollback", "set_aside", "restore")}
    for op, file, line, n in re.findall(r"^teq constraint site: (\w+) (\S+):(\d+) (\d+)$", text, re.M):
        ml = to_master(file, int(line))
        cls = classes.get((op, file, ml)) if ml else None
        if cls is None and not file.startswith("src/typer/"):
            cls = f"outside src/typer ({file})"  # the classification's population is src/typer's call lines
        elif cls is None:
            cls = "UNLISTED " + f"{file}:{line}"
            status = 1
        by[op][cls] += int(n)
    print(f"{p}\t{m.group(1) if m else 'NONE'}\t" + "\t".join(
        ", ".join(f"{k} {v}" for k, v in sorted(by[op].items())) or "-" for op in by))
sys.exit(status)
