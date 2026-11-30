import json
from runner import Failure, digest


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Failure(f"duplicate field {key}")
        result[key] = value
    return result


def table(path, keys, partial=False):
    rows = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        row = json.loads(line, object_pairs_hook=unique)
        key = row.pop("cell")
        if key not in keys or key in rows:
            raise Failure(f"{path.name}: unknown or duplicate cell {key}")
        rows[key] = row
    if not partial and keys - rows.keys():
        raise Failure(f"{path.name}: missing {sorted(keys - rows.keys())}")
    return rows


def validate(r):
    if set(r) != {"stage", "status", "output", "diagnostic"} or r["stage"] not in ("compile", "run"):
        raise Failure(f"malformed record: {r}")
    d = r["diagnostic"]
    if type(r["status"]) != int or r["status"] not in (0, 1, 2, 3) or not isinstance(r["output"], str):
        raise Failure(f"invalid status/output: {r}")
    if d is not None and not (
        isinstance(d, list) and len(d) == 5 and d[0] in ("error", "warning", "migration warning", "exception")
        and (d[1] is None or isinstance(d[1], str)) and all(type(i) == int and i >= 0 for i in d[2:4])
        and isinstance(d[4], list) and d[4]
        and (all(isinstance(s, str) for s in d[4]) or (
            d[0] == "warning" and len(d[4]) == 3 and d[4][0] == "a summary"
            and type(d[4][1]) == int and isinstance(d[4][2], str)
        ))
    ):
        raise Failure(f"invalid diagnostic: {r}")
    if (r["status"] and not d or r["stage"] == "compile" and not r["status"]
            or r["stage"] == "run" and r["status"] and (r["status"] != 1 or d[0] != "exception")):
        raise Failure(f"incomplete record: {r}")


def difference(want, got):
    if want == got:
        return None
    if got["stage"] == "compile":
        return "different refusal" if want["stage"] == "compile" else "refused"
    if want["stage"] == "compile":
        return "accepted"
    if got["status"]:
        return "runtime exception"
    return "wrong value" if got["output"] != want["output"] else "diagnostic"


def judge(key, want, got, listed):
    validate(want)
    validate(got)
    kind = difference(want, got)
    if listed is None and kind is None:
        return "pass"
    if (kind and listed and set(listed) == {"kind", "oracle", "row", "observed"}
            and listed["kind"] == kind and listed["oracle"] == digest(want)
            and listed.get("observed") == got and listed.get("row") is not None):
        return kind
    raise Failure(f"{key}: {kind or 'now passes'}; expected {want}, observed {got}, listed {listed}")


def save(path, rows):
    path.write_text("".join(json.dumps(dict(cell=key, **r), ensure_ascii=False) + "\n"
                            for key, r in sorted(rows.items())))

