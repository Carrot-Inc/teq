"""Validate the entire oracle before comparing a cell or rewriting a list."""
import json
from corpus import LEGS, applicable, cells


def read(path, cases):
    wanted = cells(cases)
    records = {}
    for i, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            raise ValueError(f"malformed record on line {i}")
        name, leg, raw = parts
        key = name, leg
        if key not in wanted:
            raise ValueError(f"unknown cell {name}/{leg}")
        if key in records:
            raise ValueError(f"duplicated record {name}/{leg}")
        c = wanted[key]
        r = json.loads(raw)
        identity = c.identity(leg)
        if not isinstance(r, dict) or any(r.get(k) != v for k, v in identity.items()):
            raise ValueError(f"wrong oracle identity {name}/{leg}")
        fields = set(r) - identity.keys()
        if r.get("scope") == "no oracle":
            if not leg.startswith("js") or fields != {"scope", "reason"} or not isinstance(r["reason"], str) or not r["reason"].strip():
                raise ValueError(f"invalid no-oracle record {name}/{leg}")
        elif not applicable(c, leg):
            if fields != {"scope", "reason"} or r["scope"] != "no counterpart" or not r["reason"]:
                raise ValueError(f"invalid counterpart {name}/{leg}")
        else:
            if type(r.get("compile")) != int or r["compile"] != 0:
                raise ValueError(f"failed compile record {name}/{leg}: {r.get('compile')}")
            if type(r.get("execution")) != int:
                raise ValueError(f"omitted execution {name}/{leg}")
            overflow = name == "publication" and leg.startswith("js")
            if r["execution"] != int(overflow) or r.get("stderr") != (
                    "RangeError: Maximum call stack size exceeded" if overflow else ""):
                raise ValueError(f"failed execution record {name}/{leg}")
            if (fields != {"compile", "execution", "stdout", "stderr", "values", "effects", "scope"} or
                    not isinstance(r["stdout"], str) or not isinstance(r["effects"], dict) or
                    any(type(n) != int for n in r["effects"].values()) or any(r.get(k) != v for k, v in c.transcript(r["stdout"]).items())):
                raise ValueError(f"wrong transcript {name}/{leg}")
        records[key] = r
    missing = wanted.keys() - records.keys()
    if missing:
        raise ValueError("missing record " + "/".join(min(missing)))
    for name, c in cases.items():
        def result(leg):
            r = records[name, leg]
            return tuple(r.get(k) for k in ("scope", "reason", "compile", "execution", "stdout", "stderr", "effects", "values"))
        if result("js-lean") != result("js-library") or result("interp") != result("jvm"):
            raise ValueError(f"inconsistent platform records {name}")
        js_missing = records[name, "js-lean"]["scope"] == "no oracle"
        differs = c.platforms == "both" and not js_missing and result("jvm")[2:] != result("js-lean")[2:]
        for leg in LEGS:
            if js_missing and leg.startswith("js"):
                continue
            if applicable(c, leg) and records[name, leg]["scope"] != ("platform-defined" if differs else c.platforms):
                raise ValueError(f"inconsistent platform designation {name}/{leg}")
    return records
