"""The comparison of one cell: scalac 3.8.4's observation against this compiler's, with no intersection.

THE STATE of a cell, from the two builds (an exit status judged with its located errors, observe.build_stage):
`both build`; `refused here` (scalac builds it, this compiler refuses it: a row with the refusal's first line);
`scalac rejects` (a diagnostic row of scalac's errors; this compiler building it is a row like any other,
`built here`); `refused with no record` (this compiler's refusal on stderr alone, its diagnostics file holding no
error: sides.py; a row with stderr's first line, whatever scalac did); `does not link` (this compiler built it and a
class of it does not link: one row holding every such class with the verifier's first line, and no class row, no run
compared); `neither` (both reject it: their errors compared by the board's judge, `dotty.comparable`). A build
that ended abnormally on either side (a timeout, a signal, a panic, an exit status no compiler documents, an error
with exit 0 or a failure with no located error) is `abnormal`, never one of the four.

THE ROWS of a cell, each (class, member, what, scalac's value, this compiler's value): a class one side lacks; for
a class both have, its version, access flags, superclass, interfaces and each class attribute, and `unread` where
either side holds an attribute the one reader cannot read (a row even where both sides' are alike: what is not
read is not compared); each field and method one
side lacks; for a member both have, its flags, its place among the methods, each attribute and the references of
its code (a row a family of what the differing references refer to, `references: <family>`, or `references:
order`) and its exception table's catch types (`catches`); the order of the methods both hold (`order`: their place among the class's methods); a method one side
lacks whose name the other side holds once with another descriptor is one row `descriptor` instead of two; and
the run's value where both sides ran (a program one side does not build is its build row)."""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
from dotty import comparable  # noqa: E402
import rules  # noqa: E402

ABSENT = "absent"


UNRECORDED = "refused with no record"
UNLINKED = "does not link"


def state(sc, tq):
    sb, tb = sc["build"], tq["build"]
    if sb["abnormal"] or tb["abnormal"]:
        return "abnormal"
    if tq.get("unlinked"):
        return UNLINKED
    if tb.get("refusal"):
        return UNRECORDED
    if sb["exit"] == 0:
        return "both build" if tb["exit"] == 0 else "refused here"
    return "scalac rejects" if tb["exit"] == 0 else "neither"


def first_error(build):
    for d in build["diagnostics"]:
        if d["severity"] == "error":
            return f"{Path(d['file']).name if d['file'] else '-'}:{d['line']}:{d['column']}: {(d['message'] or [''])[0]}"
    return None


def judged(build):
    out = []
    for d in build["diagnostics"]:
        c = comparable(d["severity"], Path(d["file"]).name if d["file"] else None, d["line"], d["column"], d["message"])
        if c is not None and d["severity"] == "error":
            out.append(list(c[0]))
    return out


def member_rows(cls, kind, a, b):
    """Rows of one field or method both sides hold. Its code's references compared as multisets a family of what
    they refer to (rules.reference_family), and in order where the multisets agree."""
    out = []
    if a["access"] != b["access"]:
        out.append((cls, kind, "access", a["access"], b["access"]))
    for name in sorted(set(a["attributes"]) | set(b["attributes"])):
        x, y = a["attributes"].get(name, ABSENT), b["attributes"].get(name, ABSENT)
        if x != y:
            out.append((cls, kind, f"attribute {name}", x, y))
    if a.get("catches") != b.get("catches"):
        out.append((cls, kind, "catches", a.get("catches"), b.get("catches")))
    ra, rb = a.get("refs"), b.get("refs")
    if ra != rb:
        if ra is None or rb is None:
            out.append((cls, kind, "references: other reference", ra, rb))
            return out
        ca, cb = Counter(map(canonical, ra)), Counter(map(canonical, rb))
        gone, new = ca - cb, cb - ca
        fams = {}
        for side, c in ((0, gone), (1, new)):
            for k, n in sorted(c.items()):
                v = json.loads(k)
                fams.setdefault(rules.reference_family(v), ([], []))[side].extend([v] * n)
        for fam in sorted(fams):
            out.append((cls, kind, f"references: {fam}", fams[fam][0], fams[fam][1]))
        if not fams:
            out.append((cls, kind, "references: order", ra, rb))
    return out


def class_rows(name, a, b):
    out = []
    for what in ("version", "access", "super", "interfaces"):
        if a[what] != b[what]:
            out.append((name, "-", what, a[what], b[what]))
    for attr in sorted(set(a["attributes"]) | set(b["attributes"])):
        x, y = a["attributes"].get(attr, ABSENT), b["attributes"].get(attr, ABSENT)
        if x != y:
            out.append((name, "-", f"attribute {attr}", x, y))
    if a.get("unread") or b.get("unread"):
        out.append((name, "-", "unread", a.get("unread"), b.get("unread")))
    for group, label in (("fields", "field"), ("methods", "method")):
        ma, mb = a[group], b[group]
        pairs = {k: k for k in set(ma) & set(mb)}
        only_a, only_b = sorted(set(ma) - set(mb)), sorted(set(mb) - set(ma))
        if group == "methods":
            na, nb = {}, {}
            for k in only_a:
                na.setdefault(k[:k.index("(")], []).append(k)
            for k in only_b:
                nb.setdefault(k[:k.index("(")], []).append(k)
            for n in sorted(set(na) & set(nb)):
                if len(na[n]) == 1 and len(nb[n]) == 1:
                    ka, kb = na[n][0], nb[n][0]
                    pairs[ka] = kb
                    out.append((name, f"{label} {n}", "descriptor", ka[len(n):], kb[len(n):]))
        paired_b = set(pairs.values())
        for k in only_a:
            if k not in pairs:
                out.append((name, f"{label} {k}", "present", "present", ABSENT))
        for k in only_b:
            if k not in paired_b:
                out.append((name, f"{label} {k}", "present", ABSENT, "present"))
        for k in sorted(pairs):
            out += member_rows(name, f"{label} {k}", ma[k], mb[pairs[k]])
        if group == "methods":
            sa = sorted(pairs, key=lambda k: ma[k]["place"])
            sb = sorted(pairs, key=lambda k: mb[pairs[k]]["place"])
            if sa != sb:
                out.append((name, "-", "order", sa, sb))
    return out


def rows(sc, tq):
    """(state, [(class, member, what, scalac's value, this compiler's value)])."""
    st = state(sc, tq)
    out = []
    if st == "abnormal":
        return st, out
    if st == UNLINKED:
        said = "built" if sc["build"]["exit"] == 0 else f"rejected: {first_error(sc['build'])}"
        return st, [("-", "-", "build", said, [UNLINKED, tq["unlinked"]])]
    if st == UNRECORDED:
        said = "built" if sc["build"]["exit"] == 0 else f"rejected: {first_error(sc['build'])}"
        out.append(("-", "-", "build", said, f"refused with no record: {tq['build']['refusal']}"))
    if st == "refused here":
        out.append(("-", "-", "build", "built", f"refused: {first_error(tq['build'])}"))
    elif st == "scalac rejects":
        out.append(("-", "-", "build", f"rejected: {first_error(sc['build'])}", "built"))
    elif st == "neither":
        a, b = judged(sc["build"]), judged(tq["build"])
        if a != b:
            out.append(("-", "-", "rejection", a, b))
    if st == "both build":
        ca, cb = sc["classes"], tq["classes"]
        for n in sorted(set(ca) - set(cb)):
            out.append((n, "-", "class", "present", ABSENT))
        for n in sorted(set(cb) - set(ca)):
            out.append((n, "-", "class", ABSENT, "present"))
        for n in sorted(set(ca) & set(cb)):
            out += class_rows(n, ca[n], cb[n])
    ra, rb = sc.get("run"), tq.get("run")
    if (ra is None) != (rb is None) and st == "both build":
        out.append(("-", "-", "run", [ra["exit"], ra["timed_out"], ra["stdout"]] if ra else ABSENT,
                    [rb["exit"], rb["timed_out"], rb["stdout"]] if rb else ABSENT))
    elif ra is not None and rb is not None:
        va, vb = [ra["exit"], ra["timed_out"], ra["stdout"]], [rb["exit"], rb["timed_out"], rb["stdout"]]
        if va != vb:
            out.append(("-", "-", "run", va, vb))
    return st, out


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
