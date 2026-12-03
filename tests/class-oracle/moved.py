"""The whole form as a slice's proof: two binaries of this compiler (master's and the head's) against one scalac
record, and every row that MOVED between them, each with its rule (run.sh --whole --master BIN [--claims FILE]).

A ROW is keyed by (cell, class, member, what) and carries its rule (rules.mechanism) and its two values. It moved:
- `turned`: differing at master, equal at the head;
- `broken`: equal at master, differing at the head (the cell in the same state under both);
- `changed`: differing at both, with another value or under another rule;
- `state`: the cell's state is another under each binary, so the row is compared under one of them alone.
THE ORDER OF A METHOD's REFERENCES between the two binaries is compared beside the rows, always: a row against
scalac compares a method's references as multisets a family, so a reference both binaries hold in another order
beside a family's difference (`a(); b()` swapped where boxing already differs) would move no row. Each binary's
whole ordered list is kept in the two-binary record, and a method both hold whose two lists keep a common reference
in another order (their longest common subsequence shorter than their common multiset) is a row `references in
order between the binaries`, `changed`, carrying the rule of the method's `references: order` row (rules.mechanism).
A reference one binary alone holds is the family rows' (a multiset that differs between the binaries always moves
a family row).
A row is CLAIMED where every rule it carries (at master, at the head) is a claimed one. A run with claims fails where
a moved row is of no claimed rule, where a row is broken, where no claimed row turned, and where a claim names a rule
no row carries under either binary.

THE SUMMARY (`whole-summary.tsv`): the whole run's rows counted a rule (rows, cells) and its cells counted a state,
bound to the population (each cell's files), to scalac's side (each cell's record, the capture's included) and to the
tools that make it; compared on every whole run, written only by `run.sh --whole --capture DIR --record`."""
import hashlib
import json
from collections import Counter
from pathlib import Path

import compare
import rules

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SUMMARY = HERE / "whole-summary.tsv"
SUMMARY_TOOLS = [REPO / "tests" / "support" / p for p in ("class_file_rows.py", "classdiff.py", "program_observation.py")] + \
    [HERE / p for p in ("sides.py", "compare.py", "rules.py", "run.py", "population.py", "moved.py")] + \
    [REPO / "tests" / "lifted-members" / p for p in ("lifted_rows.py", "Members.scala", "scalac_side.py", "observe.py")] + \
    [REPO / "tests" / "board" / "dotty.py"]
HEADER = "# The whole form's summary at master (tests/class-oracle/moved.py): `rule\\t<rule>\\t<rows>\\t<cells>` and " \
    "`state\\t<state>\\t<cells>`; written by run.sh --whole --capture DIR --record"
BINDING = "# binding: "


def keyed(details):
    """{(cell, class, member, what): (rule, scalac's value, this compiler's value)} of a run's rows, and the keys
    found twice (a fault: a row's identity is its key)."""
    out, twice = {}, []
    for cid, ds in details.items():
        for mech, (cls, member, what, a, b) in ds:
            k = (cid, cls, member, what)
            if k in out:
                twice.append(k)
            out[k] = (mech, compare.canonical(a), compare.canonical(b))
    return out, twice


def common_out_of_order(ra, rb):
    """Whether two ordered lists of references keep a reference both hold in another order: their longest common
    subsequence is shorter than their common multiset."""
    ka, kb = [compare.canonical(r) for r in ra], [compare.canonical(r) for r in rb]
    common = sum((Counter(ka) & Counter(kb)).values())
    both = set(ka) & set(kb)
    xa, xb = [k for k in ka if k in both], [k for k in kb if k in both]
    row = [0] * (len(xb) + 1)
    for x in xa:
        diag = 0
        for j, y in enumerate(xb, 1):
            up = row[j]
            row[j] = diag + 1 if x == y else max(row[j], row[j - 1])
            diag = up
    return row[-1] < common


def reordered(m_obs, h_obs, records, m_states, h_states):
    """{(cell, class, member, what): (rule, master's list, the head's list)} of the methods both binaries hold, in
    cells built under both, whose ordered references keep a common reference in another order."""
    out = {}
    for cid in sorted(set(m_obs) & set(h_obs)):
        if m_states.get(cid) != "both build" or h_states.get(cid) != "both build" or cid not in records:
            continue
        mc, hc = m_obs[cid].get("classes", {}), h_obs[cid].get("classes", {})
        for cls in sorted(set(mc) & set(hc)):
            mm, hm = mc[cls]["methods"], hc[cls]["methods"]
            for k in sorted(set(mm) & set(hm)):
                ra, rb = mm[k].get("refs"), hm[k].get("refs")
                if ra is None or rb is None or ra == rb or not common_out_of_order(ra, rb):
                    continue
                row = (cls, f"method {k}", "references: order", ra, rb)
                out[(cid, cls, f"method {k}", "references in order between the binaries")] = (
                    rules.mechanism(row, records[cid], h_obs[cid]), compare.canonical(ra), compare.canonical(rb))
    return out


def moved(m_states, m_details, h_states, h_details, m_obs, h_obs, records):
    """[(kind, key, rules, master's row or None, the head's row or None)] in key order, and the faults. Beside the
    rows against scalac, each method's order of references between the binaries (`reordered`)."""
    m, mt = keyed(m_details)
    h, ht = keyed(h_details)
    faults = [f"a row twice under master: {k}" for k in mt] + [f"a row twice under the head: {k}" for k in ht]
    faults += [f"{c}: compared under master alone" for c in sorted(set(m_states) - set(h_states))]
    faults += [f"{c}: compared under the head alone" for c in sorted(set(h_states) - set(m_states))]
    out = []
    for k in sorted(set(m) | set(h), key=lambda k: json.dumps(k)):
        a, b = m.get(k), h.get(k)
        if a == b:
            continue
        same_state = m_states.get(k[0]) == h_states.get(k[0])
        kind = "changed" if a and b else ("state" if not same_state else ("turned" if a else "broken"))
        out.append((kind, k, sorted({r[0] for r in (a, b) if r}), a, b))
    for k, (rule, la, lb) in sorted(reordered(m_obs, h_obs, records, m_states, h_states).items(), key=lambda e: json.dumps(e[0])):
        out.append(("changed", k, [rule], (rule, "in order", la), (rule, "in order", lb)))
    return out, faults


def judge_moves(moves, claims, m_details, h_details):
    """The reds of a run with claims (a list of rules)."""
    reds = []
    present = {mech for ds in (*m_details.values(), *h_details.values()) for mech, _ in ds}
    for c in claims:
        if c not in present:
            reds.append(f"a claim names a rule no row carries under either binary: {c}")
    for kind, k, rs, _, _ in moves:
        if kind == "broken":
            reds.append(f"a row turned from equal to differing: {k} ({', '.join(rs)})")
        elif not set(rs) <= set(claims):
            reds.append(f"a moved row of no claimed rule ({kind}): {k} ({', '.join(rs)})")
    if claims and not any(kind == "turned" and set(rs) <= set(claims) for kind, _, rs, _, _ in moves):
        reds.append("no claimed row turned")
    return reds


def summary(states, details):
    rows = Counter(m for ds in details.values() for m, _ in ds)
    cells = Counter(m for ds in details.values() for m in {m for m, _ in ds})
    out = {("rule", r): (rows[r], cells[r]) for r in rows}
    out.update({("state", s): (n,) for s, n in Counter(states.values()).items()})
    return out


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def binding(chosen, records, pinned):
    """What the summary is bound to: the population (each cell's files by name and bytes), scalac's side (each
    cell's record as the run reads it, the capture's included) and the tools that make the summary."""
    population = digest(sorted([c[0], {n: hashlib.sha256(t.encode()).hexdigest() for n, t in c[1].items()}] for c in chosen))
    scalac = digest(sorted([c[0], digest(pinned(records[c[0]]))] for c in chosen if c[0] in records))
    tools = {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in SUMMARY_TOOLS}
    return {"population": population, "scalac": scalac, "tools": tools}


def render(bound, summ):
    lines = [HEADER, BINDING + json.dumps(bound, sort_keys=True, separators=(",", ":"))]
    for (kind, name), v in sorted(summ.items()):
        lines.append("\t".join([kind, name, *map(str, v)]))
    return "\n".join(lines) + "\n"


def read(text):
    """(binding or None, {(kind, name): counts}, faults) of a kept summary."""
    bound, out, faults = None, {}, []
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith(BINDING):
            bound = json.loads(line[len(BINDING):])
            continue
        if not line or line.startswith("#"):
            continue
        f = line.split("\t")
        ok = (f[0] == "rule" and len(f) == 4) or (f[0] == "state" and len(f) == 3)
        if not ok or not all(x.isdigit() for x in f[2:]):
            faults.append(f"whole-summary.tsv line {n} is malformed")
            continue
        if (f[0], f[1]) in out:
            faults.append(f"whole-summary.tsv holds {f[0]} {f[1]} twice")
        out[(f[0], f[1])] = tuple(int(x) for x in f[2:])
    if bound is None:
        faults.append("whole-summary.tsv names no binding")
    return bound, out, faults


def compare_summary(text, bound, summ):
    """The reds of a whole run's summary against the kept one: a stale binding (each part named), a malformed
    record, and every rule or state whose counts moved."""
    was, kept, reds = read(text)
    if was is not None:
        for part in ("population", "scalac"):
            if was.get(part) != bound[part]:
                reds.append(f"STALE SUMMARY: its {part} is not the run's")
        for tool in sorted(set(was.get("tools", {})) | set(bound["tools"])):
            if was.get("tools", {}).get(tool) != bound["tools"].get(tool):
                reds.append(f"STALE SUMMARY: the tool {tool} is not the one it was made with")
    for k in sorted(set(kept) | set(summ)):
        if kept.get(k) != summ.get(k):
            reds.append(f"SUMMARY MOVED {k[0]} {k[1]}: kept {kept.get(k, 'none')}, now {summ.get(k, 'none')}")
    return reds
