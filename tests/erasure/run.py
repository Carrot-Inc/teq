"""Compare JVM members for each type form, array depth and declaration position.

The default measures the whole matrix and the source probes. --tenth samples both.
--oracle runs scalac. --measure FILE saves a measurement and --check FILE replays it.
A whole saved measurement can write scalac.jsonl (--oracle --write-oracle PATH) or
known.tsv (--write-known PATH). A scalac crash or an isolated, unlocated diagnostic
is recorded by cell as no oracle. Harness failures fail the run. --work DIR keeps class files and failure transcripts.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from generate import cases
import row_cases
from observe import HERE, LIMITS, SCALA, measure, producer
from compiler_failure import valid_failure
from matrix_records import exact_ids, parse, read_table, record_digest, write_table
from refusals import same_build, validate_error
from selftest import selftest

VERSION = {"format": 2, "scalac": SCALA,
           "generator": hashlib.sha256((HERE / "generate.py").read_bytes()).hexdigest(),
           "row_sources": hashlib.sha256(b"".join(p.name.encode() + b"\0" + p.read_bytes() + b"\0"
                                                for p in sorted((HERE / "rows").glob("*.scala")))).hexdigest(),
           "fixtures": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((HERE / "fixtures").iterdir())}}


def sample(group):
    # Rotate the position across triples of array depths so the tenth covers every
    # position as well as every type form and depth.
    matrix = [case for case in group if case[1][0] != "row"]
    probes = [case for case in group if case[1][0] == "row"]
    return [case for case in matrix if int(case[0][-1]) == (int(case[0][1:4]) * 3 + case[1][2]) % 10] + probes[::10]


def validate_members(key, members):
    seen = set()
    for member in members:
        if not isinstance(member, dict):
            raise ValueError(f"{key}: invalid member {member}")
        exact_ids(key, {"flags", "name", "descriptor"}, member)
        if (type(member["flags"]) != int or not 0 <= member["flags"] <= 65535
                or not all(isinstance(member[k], str) and member[k] for k in ("name", "descriptor"))):
            raise ValueError(f"{key}: invalid member {member}")
        identity = (member["name"], member["descriptor"])
        if identity in seen:
            raise ValueError(f"{key}: duplicate member in record: {identity}")
        seen.add(identity)


def failed(row):
    return "compiler_failure" in row or "duplicate_member" in row


def validate(key, row, oracle, meta):
    if "no_oracle" in row:
        reason = row["no_oracle"]
        if not oracle or not isinstance(reason, str):
            raise ValueError(f"{key}: invalid no-oracle record")
        if reason == "unlocated scalac error":
            exact_ids(key, {"no_oracle", "message"}, row)
            if not isinstance(row["message"], list) or not row["message"] or not all(
                    isinstance(line, str) and line.strip() for line in row["message"]):
                raise ValueError(f"{key}: missing unlocated error message")
        elif re.fullmatch(r"scalac crashed in \S+", reason):
            exact_ids(key, {"no_oracle"}, row)
        else:
            raise ValueError(f"{key}: unknown no-oracle reason")
        return
    if "compiler_failure" in row:
        exact_ids(key, {"compiler_failure"}, row)
        if oracle or not valid_failure(row["compiler_failure"]):
            raise ValueError(f"{key}: invalid compiler failure")
        return
    if "duplicate_member" in row:
        exact_ids(key, {"duplicate_member"}, row)
        member = row["duplicate_member"]
        if not isinstance(member, dict):
            raise ValueError(f"{key}: invalid duplicate member failure: {member}")
        exact_ids(key, {"kind", "owner", "name", "descriptor"}, member)
        if (oracle or member["kind"] not in ("method", "field")
                or not all(isinstance(member[k], str) and member[k] for k in ("owner", "name", "descriptor"))):
            raise ValueError(f"{key}: invalid duplicate member failure: {member}")
        return
    position = meta[3]
    build = row["build"]
    if build != "built":
        exact_ids(key, {"build"}, row)
        validate_error(build, oracle)
        if build["file"] != key + ".scala":
            raise ValueError(f"{key}: diagnostic in {build['file']}")
        return
    if position == "row":
        mode, *args = meta[1].split()
        if mode == "check":
            exact_ids(key, {"build"}, row)
        elif mode in ("jvm", "js", "split-js"):
            exact_ids(key, {"build", "status", "output"}, row)
            if type(row["status"]) != int or row["status"] < 0 or not isinstance(row["output"], str):
                raise ValueError(f"{key}: invalid program output")
        else:
            exact_ids(key, {"build", "owner", "member", mode}, row)
            if [row["owner"], row["member"]] != args or not isinstance(row[mode], list):
                raise ValueError(f"{key}: invalid member observation")
            if mode == "members":
                validate_members(key, row[mode])
                if not row[mode] or any(m["name"] != row["member"] for m in row[mode]):
                    raise ValueError(f"{key}: invalid member observation")
            elif mode not in ("class-constants", "calls") or not all(isinstance(v, str) for v in row[mode]):
                raise ValueError(f"{key}: invalid {mode} observation")
        return
    roles = {"field": ("storage", "getter"), "default": ("getter", "method"), "override": ("implementation", "bridge"),
             "lambda": ("implementation", "thunk")}.get(position, ("method",))
    exact_ids(key, {"owner", "build", *roles} | ({"load"} if position == "local" else set()), row)
    if row["owner"] != key + "/Probe":
        raise ValueError(f"{key}: wrong owner {row['owner']}")
    for role in roles:
        if not isinstance(row[role], list) or (not row[role] and role not in ("bridge", "thunk", "storage")):
            raise ValueError(f"{key}: invalid {role}")
        validate_members(key, row[role])
    if position == "local" and (oracle or row["load"] is not None):
        if row["load"] not in ("aload", "iload", "lload", "fload", "dload"):
            raise ValueError(f"{key}: missing or invalid local load")


def differences(ref, row):
    if failed(ref) or failed(row):
        return set() if ref == row else (ref.keys() | row.keys()) & {"compiler_failure", "duplicate_member"}
    if not same_build(ref["build"], row["build"]):
        return {"build"}
    if row["build"] != "built":
        return set()
    changed = set()
    for field in ref.keys() | row.keys():
        if ref.get(field) == row.get(field):
            continue
        a, b = ref.get(field), row.get(field)
        if (isinstance(a, list) and isinstance(b, list) and len(a) == len(b)
                and all(isinstance(m, dict) for m in a + b)):
            for i, (x, y) in enumerate(zip(a, b)):
                changed.update(f"{field}[{i}].{k}" for k in x.keys() | y.keys() if x.get(k) != y.get(k))
        else:
            changed.add(field)
    return changed


def classification(ref, row, fields):
    if "compiler_failure" in row:
        return row["compiler_failure"]
    if "duplicate_member" in row:
        return "duplicate member"
    if fields == {"build"}:
        if isinstance(ref["build"], dict) and ref["build"].get("reader"):
            return "reader: blind"
        return "refusal" if isinstance(row["build"], dict) and isinstance(ref["build"], dict) else "build"
    return "+".join(sorted({f.rsplit(".", 1)[-1] for f in fields}))


def code(row):
    return (row["build"].get("id") or "-") if isinstance(row.get("build"), dict) else "-"


def known_line(key, ref, row, audit):
    fields = differences(ref, row)
    return "\t".join((key, classification(ref, row, fields), ",".join(sorted(fields)), code(ref), record_digest(ref),
                      json.dumps(row, ensure_ascii=False, separators=(",", ":")), audit.get(key, "-")))


def read_known(path, oracle, meta, audit):
    known = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        key, kind, fields, scalac_code, listed_against, text, audit_ids = line.split("\t")
        if audit_ids != audit.get(key, "-"):
            raise ValueError(f"{key}: wrong audit rows")
        if key in known or key not in oracle:
            raise ValueError(f"unknown or duplicate known cell {key}")
        if listed_against != record_digest(oracle[key]):
            raise ValueError(f"{path}: scalac's record of {key} changed since the cell was listed")
        row = parse(text)
        validate(key, row, False, meta[key])
        if "no_oracle" in oracle[key] and not failed(row):
            raise ValueError(f"{key}: a value cannot be judged without an oracle")
        changes = differences(oracle[key], row)
        if (not changes or kind != classification(oracle[key], row, changes)
                or fields != ",".join(sorted(changes)) or scalac_code != code(oracle[key])):
            raise ValueError(f"{key}: inconsistent known fields, classification or scalac code")
        known[key] = row
    return known


def judge(oracle, rows, known, scalac=False):
    tally = Counter()
    issues = []
    for key, actual in rows.items():
        ref = oracle[key]
        if "no_oracle" in ref:
            tally["no oracle"] += 1
            if scalac:
                if ref != actual:
                    issues.append(f"{key}: expected {ref}, observed {actual}")
            elif actual != known.get(key) and (failed(actual) or key in known):
                issues.append(f"{key}: compiler failure changed: expected {known.get(key)}, observed {actual}")
            continue
        if "no_oracle" in actual:
            issues.append(f"{key}: lost scalac oracle: {actual}")
            continue
        changed = ref != actual if scalac else bool(differences(ref, actual))
        tally["different" if changed else "equal"] += 1
        tally["joint refusals"] += isinstance(ref["build"], dict) and isinstance(actual.get("build"), dict)
        tally["refused alike"] += not changed and isinstance(actual.get("build"), dict)
        if scalac:
            if changed:
                issues.append(f"{key} scalac code {code(ref)}: expected {ref}, observed {actual}")
        elif changed != (key in known) or differences(known.get(key, ref), actual):
            fields = sorted(differences(known.get(key, ref), actual))
            reason = "became equal while listed" if not changed else f"unexpected {fields}: {actual}"
            issues.append(f"{key} scalac code {code(ref)}: {reason}")
    return tally, issues


def compare(args, group, suite, work, check_runner=False):
    meta = {k: m for k, m, _ in group}
    if len(group) != len(meta):
        raise ValueError("duplicate generated cell")
    if not group:
        raise ValueError("empty generated set")
    family = getattr(args, "family", "all")
    selected = [c for c in group if family == "all" or (c[1][0] == "row") == (family == "rows")]
    if args.tenth:
        selected = sample(selected)
    if not selected:
        raise ValueError("empty selected set")
    if check_runner:
        selftest(run, VERSION)
    start = monotonic()
    ids = [k for k, _, _ in selected]
    side = "scalac" if args.oracle else "teq"
    version = VERSION | {"side": side, "sample": "tenth" if args.tenth else "whole"}
    if family != "all":
        version["family"] = family
        if family == "matrix":
            del version["row_sources"]

    def read(path, header, keys, oracle):
        return read_table(path, header, keys, lambda k, row: validate(k, row, oracle, meta[k]))

    times = {}
    if args.check:
        rows = read(args.check, version, ids, args.oracle)
    else:
        matrix = [case for case in selected if case[1][0] != "row"]
        probes = [case for case in selected if case[1][0] == "row"]
        jar = producer(work) if matrix else None
        binary = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
        rows = {}
        for start_at in range(0, len(matrix), 240):
            batch = matrix[start_at:start_at + 240]
            directory = work / f"batch-{start_at}"
            observed = measure(directory, batch, args.oracle, binary, os.environ["SL"], jar, times)
            write_table(directory / "observed.jsonl", version, observed)
            rows.update(observed)
            print(f"{side}: {len(rows)} of {len(selected)} cells measured", flush=True)
        if probes:
            observed = row_cases.collect(work / "rows", probes, args.oracle, os.environ["SL"], binary, times)
            write_table(work / "rows" / "observed.jsonl", version, observed)
            rows.update(observed)
        exact_ids("measurement", ids, rows)
        for key, row in rows.items():
            validate(key, row, args.oracle, meta[key])

    if args.write_oracle:
        write_table(args.write_oracle, VERSION, rows)
        print(f"erasure: recorded {len(rows)} scalac cells, {sum('no_oracle' in r for r in rows.values())} no oracle")
        return 0

    capturing = not args.check and args.measure
    oracle = rows if capturing and args.oracle else read(suite / "scalac.jsonl", VERSION, meta, True)
    if not args.check:
        right = [t for k, t in times.items() if "no_oracle" not in oracle[k] and
                 (rows[k] == oracle[k] if args.oracle else not differences(oracle[k], rows[k]))]
        print(f"bounds: {LIMITS['build']} s a build, {LIMITS['cell']} s a program; "
              f"slowest right cell (including its batch build) {max(right, default=0):.3f} s")
    if capturing:
        write_table(args.measure, version, rows)
        print(f"erasure: {len(rows)} of {len(ids)} cells recorded with {side}, "
              f"{sum('no_oracle' in oracle[k] for k in rows)} no oracle, {monotonic() - start:.1f} s")
        return 0

    audit = {} if args.oracle else row_cases.audit_rows(suite / "rows.tsv")
    if args.write_known:
        valid = {k: r for k, r in rows.items() if "no_oracle" not in oracle[k] or failed(r)}
        lines = [known_line(k, oracle[k], row, audit) for k, row in sorted(valid.items()) if differences(oracle[k], row)]
        args.write_known.write_text("# id\tkind\tfields\tscalac code\tscalac record digest\tobserved record\trows\n" + "\n".join(lines) + "\n")
        print(f"erasure: recorded {len(lines)} known differences, {sum('no_oracle' in oracle[k] for k in rows)} no oracle")
        return 0
    known = {} if args.oracle else read_known(suite / "known.tsv", oracle, meta, audit)
    tally, issues = judge(oracle, rows, known, args.oracle)
    reasons = Counter(oracle[k]["no_oracle"] for k in rows if "no_oracle" in oracle[k])
    if reasons:
        print("no oracle: " + ", ".join(f"{reason} ({count})" for reason, count in sorted(reasons.items())))
    for key, actual in rows.items():
        if "compiler_failure" in actual:
            print(f"{key}: {actual['compiler_failure']} ({'listed' if key in known else 'unlisted'})")
    for issue in issues:
        print("FAIL " + issue)
    if args.oracle:
        summary = f"scalac {SCALA}, {len(rows) - len(issues)} of {len(rows)} cells match the record"
    else:
        summary = (f"{len(rows)} cells, {tally['equal']} equal, {len(known.keys() & rows.keys())} listed, "
                   f"{tally['joint refusals']} jointly refused ({tally['refused alike']} refused alike)")
    summary += f", {tally['no oracle']} no oracle"
    print(f"erasure: {summary}; {monotonic() - start:.1f} s {'RED' if issues else 'GREEN'}")
    return int(bool(issues))


def run(args, group, suite, work, check_runner=False):
    try:
        return compare(args, group, suite, work, check_runner)
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        print(f"FAIL erasure: {error}")
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--whole", action="store_true")
    mode.add_argument("--tenth", action="store_true")
    parser.add_argument("--oracle", action="store_true")
    parser.add_argument("--family", choices=("all", "matrix", "rows"), default="all")
    io = parser.add_mutually_exclusive_group()
    io.add_argument("--measure", type=Path, metavar="RECORD")
    io.add_argument("--check", type=Path, metavar="RECORD")
    write = parser.add_mutually_exclusive_group()
    write.add_argument("--write-oracle", type=Path)
    write.add_argument("--write-known", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.write_oracle or args.write_known:
        if not args.check or args.tenth or args.family != "all" or args.oracle != bool(args.write_oracle):
            parser.error("writing requires a complete checked measurement of the corresponding compiler")
    if args.self_test:
        selftest(run, VERSION)
        return 0
    group = [*cases(), *row_cases.cases()]
    if args.work:
        args.work.mkdir(parents=True)
        return run(args, group, HERE, args.work.resolve(), check_runner=True)
    with TemporaryDirectory(prefix="teq-erasure.") as root:
        return run(args, group, HERE, Path(root), check_runner=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"FAIL erasure: {error}")
