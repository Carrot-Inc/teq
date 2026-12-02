"""Exact JVM method keys, ordered operand differences and the board diagnostic comparison."""
from collections import Counter, defaultdict

from observe import json_text, judgment


def indexed(refs):
    counts = Counter()
    by_occurrence = {}
    for i, ref in enumerate(refs):
        key = tuple(ref)
        by_occurrence[key, counts[key]] = (i, ref)
        counts[key] += 1
    return by_occurrence


def gaps(entries, common):
    previous = None
    pending = []
    result = {}
    for key, item in entries.items():
        if key in common:
            if pending:
                result[previous, key] = pending
            previous, pending = key, []
        else:
            pending.append(item)
    if pending:
        result[previous, None] = pending
    return result


def ref_kind(a, b):
    if a[1:3] == b[1:3] and a[3] != b[3]:
        return "overload"
    if a[1] != b[1] and a[2:4] == b[2:4]:
        return "owner"
    if a[1:4] == b[1:4] and (a[0], a[4]) != (b[0], b[4]):
        return "opcode"
    return "member"


def changes(want, got):
    if want == got:
        return
    # An unchanged operand's nth occurrence is its nth occurrence on either side.
    left, right = indexed(want), indexed(got)
    common = left.keys() & right.keys()
    for a, b in zip((k for k in left if k in common), (k for k in right if k in common)):
        if a != b:
            i, before = left[a]
            j, after = right[b]
            yield f"{i}/{j}", "order", before, after
    lg, rg = gaps(left, common), gaps(right, common)
    for interval in dict.fromkeys([*lg, *rg]):
        a, b = lg.get(interval, []), rg.get(interval, [])
        # Only equal-length runs bounded by the same exact occurrences pair by position.
        if len(a) == len(b):
            for (i, before), (j, after) in zip(a, b):
                yield f"{i}/{j}", ref_kind(before, after), before, after
        else:
            # A changed overload can require additional boxing instructions. Project the
            # interval onto each exact (owner, name); pair its occurrences only at equal multiplicity.
            groups = []
            for side in (a, b):
                by_member = defaultdict(list)
                for i, ref in side:
                    by_member[tuple(ref[1:3])].append((i, ref))
                groups.append(by_member)
            left_members, right_members = groups
            for member in dict.fromkeys([*left_members, *right_members]):
                before = left_members.get(member, [])
                after = right_members.get(member, [])
                if len(before) == len(after):
                    for (i, old), (j, new) in zip(before, after):
                        yield f"{i}/{j}", ref_kind(old, new), old, new
                else:
                    for i, old in before:
                        yield f"{i}/-", "missing", old, None
                    for j, new in after:
                        yield f"-/{j}", "extra", None, new


def method_map(rows):
    methods = {}
    for row in rows:
        if "method" in row:
            method = tuple(row["method"])
            if method in methods:
                raise ValueError(f"duplicate client method {method}")
            methods[method] = row["refs"]
    return methods


def compare(want, got):
    diffs = []
    counts = Counter()
    if not want or not got:
        raise ValueError("missing comparison result")
    if failure := next((r for r in got if "failed" in r), None):
        diffs.append(([], failure["failed"], "compiler failure", "oracle answered", failure["kind"]))
        counts["compiler failure"] += 1
        return diffs, counts
    errors = [next((r for r in side if "refused" in r), None) for side in (want, got)]
    if any(errors):
        a, b = [(r["refused"], judgment(r["diagnostic"])) if r else None for r in errors]
        if a == b:
            counts["refused alike"] += 1
        else:
            diffs.append(([], "-", "refusal", a, b))
            counts["refusal differs"] += 1
        return diffs, counts
    left, right = method_map(want), method_map(got)
    for rows, methods in ((want, left), (got, right)):
        if not methods and not any(r.get("empty") is True for r in rows):
            raise ValueError("missing client method inventory")
    for m in sorted(left.keys() | right.keys()):
        if m not in left or m not in right:
            diffs.append((list(m), "-", "method not paired", left.get(m), right.get(m)))
            counts["method not paired"] += 1
            continue
        found = list(changes(left[m], right[m]))
        counts["differing" if found else "equal"] += 1
        kinds = {d[1] for d in found}
        if kinds & {"extra", "missing"}:
            counts["extra or missing"] += 1
        if kinds == {"order"}:
            counts["order alone"] += 1
        for kind in kinds:
            counts[kind] += 1
        diffs.extend((list(m), *d) for d in found)
    return diffs, counts


def tsv(name, product, diff):
    method, index, kind, expected, actual = diff
    return "\t".join((name, product, json_text(method), index, kind, json_text(expected), json_text(actual)))


def reconcile(known, observed):
    messages = []
    before = {s.rsplit("\t", 2)[0]: s for s in known - observed if s.count("\t") == 10}
    after = {s.rsplit("\t", 2)[0]: s for s in observed - known if s.count("\t") == 10}
    changed = before.keys() & after.keys()
    for key in sorted(changed):
        messages.append(f"stale observation: {key}\n  listed {before[key].rsplit(chr(9), 2)[1:]}"
                        f"\n  observed {after[key].rsplit(chr(9), 2)[1:]}")
    for line in sorted(observed - known - {after[k] for k in changed}):
        messages.append(f"unlisted {line.split(chr(9))[4]}: {line}")
    for line in sorted(known - observed - {before[k] for k in changed}):
        messages.append(f"listed difference no longer observed: {line}")
    return messages


def judge_known(known, observed):
    failures = reconcile(known, observed)
    if failures:
        raise ValueError("\n".join(failures[:30]) + f"\n{len(failures)} differences from known.tsv")
