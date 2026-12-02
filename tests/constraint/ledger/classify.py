"""The typer's state call lines classed into the operations they are, by a scan whose rules are written here.

Usage (from the repository root): python3 tests/constraint/ledger/classify.py [--check]
Writes tests/constraint/ledger/state-calls.tsv (file, line, call, class, rule, the line's text); --check compares it with
the file instead and exits 1 on a difference. Every `.snapshot(`, `.rollback(`, `.set_aside(` and `.restore(` call line
under src/typer is one row; a line no rule classes is listed with the class `UNCLASSED`.

The rules, applied in order to a line (the function holding it is the text between the nearest `fn` above it at a
smaller indentation and the end of that function's block):
- S0 receiver: a call on an interpreter (`interp.`) or on the inliner's expansion state (`self.inline.`) is not a typer
  state operation: class `interpreter-state` or `inline-expansion-state`.
- S1 the mark's uses: for a `snapshot` bound to a name (`let m = ....snapshot()`, `let (m, ...) = (....snapshot(), ...)`),
  the rollbacks of that name in the same function, after the line:
  - none, and the mark passed on (`m.at()` or `&m` / `m` as an argument of another call): `delegated` (a callee
    decides: the mark is handed to the code that undoes);
  - none and not passed on: `kept-mark` (a position read, `m.at()` compared, or nothing undone);
  - one or more, the first at the snapshot's own indentation with no `if`, `else`, `match` arm or `return` between:
    `probe` (the state is always put back: a query that leaves no trace; dotty's `test`, an exploring fork that is
    never committed);
  - more than one, with a comparison or typing between two of them: `alternatives` (try one, undo, try the next;
    dotty's `either`, `tryEither`, the overload and conversion candidates);
  - otherwise (the rollbacks only on some paths): `transaction` (kept on success, undone on failure; dotty's
    `rollbackConstraintsUnless`, a fork committed on success).
- S2 a rollback line takes the class of the snapshot whose mark it names (`rollback(&m)` with `m` bound by a snapshot
  in the same function); a rollback of a mark not bound in the function: `undo-for-caller` (a mark from a parameter).
- S3 `set_aside` is `retained-attempt` (an attempt's whole state taken out and kept: dotty's retained state, C0
  observation 7); `restore` on the typer (`self.restore(`) is `retained-attempt-restored`.
- S4 the reporter (the reporter's interface, contract.md): a rollback line within eight lines of a removal of
  diagnostics (`diags.items.truncate(`, `.drain(`, `.split_off(`, `drop_reported_since(`, `discard_diagnostics(`,
  `drop_diagnostics_from(`, `discard_counted(`) is `drop: takes back diagnostics`, any other rollback `reset: diagnostics kept` (the trail's
  `rollback_to` touches no diagnostic); a snapshot takes the column of its rollbacks (`drop` where any of them is a
  drop, `reset` where none is, `-` where it has none); `set_aside` is `set aside: diagnostics taken out, kept`, the
  typer's `restore` `restored: diagnostics put back`; the interpreter's and the inliner's `-`.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "state-calls.tsv"
CALL = re.compile(r"([A-Za-z_][\w.]*)\.(snapshot|rollback|set_aside|restore)\(")
REMOVAL = re.compile(r"diags\.items\.(?:truncate|drain|split_off)\(|drop_reported_since\(|discard_diagnostics\(|"
                     r"drop_diagnostics_from\(|discard_counted\(")


def functions(lines):
    """For each line index, the (start, end) of the innermost `fn` holding it (by indentation)."""
    spans = []
    for i, l in enumerate(lines):
        m = re.match(r"^(\s*)(?:pub(?:\([^)]*\))?\s+)?(?:const\s+)?(?:unsafe\s+)?fn\s", l)
        if m:
            ind = len(m.group(1))
            j = i + 1
            while j < len(lines):
                t = lines[j]
                if t.strip() and len(t) - len(t.lstrip()) <= ind and not t.strip().startswith(("//", "where", ")", "->")):
                    break
                j += 1
            spans.append((i, j, ind))
    return spans


def classify_file(path):
    rows = []
    lines = path.read_text().split("\n")
    spans = functions(lines)

    def holder(i):
        best = None
        for (s, e, ind) in spans:
            if s <= i < e and (best is None or s > best[0]):
                best = (s, e, ind)
        return best or (0, len(lines), 0)

    marks = {}  # (fn start, name) -> snapshot class
    snaps = []
    for i, l in enumerate(lines):
        for m in CALL.finditer(l):
            if m.group(2) == "snapshot":
                snaps.append(i)
    # first pass: snapshots
    for i in snaps:
        l = lines[i]
        rec = CALL.search(l).group(1)
        if rec.startswith("interp"):
            rows.append((i, "snapshot", "interpreter-state", "S0"))
            continue
        nm = re.search(r"let\s+(?:mut\s+)?(?:\(\s*)?([a-z_][\w]*)", l)
        s, e, _ = holder(i)
        if not nm:
            rows.append((i, "snapshot", "UNCLASSED", "no name bound"))
            continue
        name = nm.group(1)
        ind = len(l) - len(l.lstrip())
        rb = [k for k in range(i + 1, e) if re.search(r"\.rollback\(\s*&?\s*" + re.escape(name) + r"\b", lines[k])]
        passed = any(re.search(r"[(,]\s*&?" + re.escape(name) + r"(?:\.at\(\))?\s*[,)]", lines[k]) and
                     not re.search(r"\.rollback\(", lines[k]) for k in range(i + 1, e))
        if not rb:
            cls, rule = ("delegated", "S1 passed on") if passed else ("kept-mark", "S1 no rollback")
        else:
            first = rb[0]
            between = "\n".join(lines[i + 1:first])
            same = len(lines[first]) - len(lines[first].lstrip()) == ind
            guarded = re.search(r"\b(if|else|match|return)\b|=>", between)
            if len(rb) > 1 and re.search(r"is_sub|frozen_sub|type_|check_|try_|apply|resolve|fits|matches", "\n".join(lines[rb[0]:rb[-1]])):
                cls, rule = "alternatives", "S1 several rollbacks with a try between"
            elif same and not guarded:
                cls, rule = "probe", "S1 rolled back at its own level, unconditionally"
            else:
                cls, rule = "transaction", "S1 rolled back on some paths"
        marks[(s, name)] = cls
        rows.append((i, "snapshot", cls, rule))
    for i, l in enumerate(lines):
        for m in CALL.finditer(l):
            op, rec = m.group(2), m.group(1)
            if op == "snapshot":
                continue
            if rec.startswith("interp"):
                rows.append((i, op, "interpreter-state", "S0"))
            elif rec == "self.inline":
                rows.append((i, op, "inline-expansion-state", "S0"))
            elif op == "set_aside":
                rows.append((i, op, "retained-attempt", "S3"))
            elif op == "restore":
                rows.append((i, op, "retained-attempt-restored", "S3"))
            else:
                arg = re.search(r"\.rollback\(\s*&?\s*([a-z_][\w]*)", l)
                s, e, _ = holder(i)
                key = (s, arg.group(1)) if arg else None
                if key in marks:
                    rows.append((i, op, marks[key], "S2 its snapshot's class"))
                elif arg:
                    rows.append((i, op, "undo-for-caller", "S2 a mark not bound here"))
                else:
                    rows.append((i, op, "UNCLASSED", "no mark named"))
    def drops(k):
        return any(REMOVAL.search(lines[j]) for j in range(max(0, k - 8), min(len(lines), k + 9)))

    rep = {}
    by_mark = {}
    for (i, op, cls, rule) in rows:
        if op == "rollback" and cls not in ("interpreter-state", "inline-expansion-state"):
            rep[i] = "drop: takes back diagnostics" if drops(i) else "reset: diagnostics kept"
            arg = re.search(r"\.rollback\(\s*&?\s*([a-z_][\w]*)", lines[i])
            if arg:
                s0 = holder(i)[0]
                by_mark.setdefault((s0, arg.group(1)), []).append(rep[i])
    for (i, op, cls, rule) in rows:
        if op == "snapshot" and cls != "interpreter-state":
            nm = re.search(r"let\s+(?:mut\s+)?(?:\(\s*)?([a-z_][\w]*)", lines[i])
            got = by_mark.get((holder(i)[0], nm.group(1)), []) if nm else []
            rep[i] = ("drop: takes back diagnostics" if any(g.startswith("drop") for g in got)
                      else "reset: diagnostics kept" if got else "-")
        elif op == "set_aside" and cls == "retained-attempt":
            rep[i] = "set aside: diagnostics taken out, kept"
        elif op == "restore" and cls == "retained-attempt-restored":
            rep[i] = "restored: diagnostics put back"
    return [(str(path.relative_to(ROOT)), i + 1, op, cls, rep.get(i, "-"), rule, lines[i].strip())
            for (i, op, cls, rule) in rows]


def main():
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "src/typer"], capture_output=True, text=True,
                           check=True).stdout.split()
    rows = []
    for f in sorted(files):
        if f.endswith(".rs"):
            rows += classify_file(ROOT / f)
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    text = "# Generated by tests/constraint/ledger/classify.py (its rules in its docstring); do not edit.\n" \
           "file\tline\tcall\tclass\treporter\trule\ttext\n" + "".join("\t".join(map(str, r)) + "\n" for r in rows)
    counts, reps = {}, {}
    for r in rows:
        counts.setdefault(r[2], {}).setdefault(r[3], 0)
        counts[r[2]][r[3]] += 1
        reps.setdefault(r[2], {}).setdefault(r[4], 0)
        reps[r[2]][r[4]] += 1
    summary = "; ".join(f"{op} {sum(v.values())}: " + ", ".join(f"{k} {n}" for k, n in sorted(v.items()))
                        for op, v in sorted(counts.items()))
    summary += " | the reporter: " + "; ".join(f"{op}: " + ", ".join(f"{k} {n}" for k, n in sorted(v.items()))
                                             for op, v in sorted(reps.items()))
    if "--check" in sys.argv:
        if OUT.read_text() != text:
            print("classify: state-calls.tsv differs from the scan of the tree")
            return 1
        print(f"classify: state-calls.tsv agrees ({summary})")
        return 0
    OUT.write_text(text)
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
