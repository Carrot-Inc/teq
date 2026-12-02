"""Compare JVM members for each type form, array depth and declaration position.

The default measures the whole matrix and the source probes. --tenth samples both.
--oracle runs scalac. --measure FILE saves a measurement and --check FILE replays it.
A whole saved measurement can write scalac.jsonl (--oracle --write-oracle PATH) or
known.tsv (--write-known PATH). A scalac crash or an isolated, unlocated diagnostic
is recorded by cell as no oracle. Harness failures fail the run. --work DIR keeps class files and failure transcripts.

A row holds the fields the comparison reads and `stages`, what the compiler and the JVM did for that one
program. A line of known.tsv carries the digests of scalac's row and of this compiler's, stages included.
"""
import argparse
from collections import Counter
from contextlib import nullcontext
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from generate import cases
import named
import row_cases
from observe import HERE, LIMITS, SCALA, fixtures, measure, producer
from compiler_failure import valid_failure
from matrix_records import exact_ids, parse, read_table, record_digest, write_table
import normaliser_census
from program_observation import sha256 as digest, verify_stages
import record_inputs
from refusals import same_build, validate_error

VERSION = {"format": 3, "scalac": SCALA, "inputs": record_inputs.digests(HERE)}
AGAIN = ("tests/erasure/run.sh --oracle --whole --measure FILE && "
         "tests/erasure/run.sh --oracle --whole --check FILE --write-oracle tests/erasure/scalac.jsonl")

LIST_HEADER = "# id\tkind\tfields\tscalac code\tscalac record digest\tscalac sha256\tteq sha256\tobserved record\trows"

NO_ORACLE = {
    "e017a0p4": "scalac crashed in erasure",
    "e017a1p4": "scalac crashed in erasure",
    "e017a2p4": "scalac crashed in erasure",
    "e021a0p4": "scalac crashed in erasure",
    "e021a1p4": "scalac crashed in erasure",
    "e021a2p4": "scalac crashed in erasure",
    "e060a0p0": "unlocated scalac error",
    "e060a0p3": "unlocated scalac error",
    "e060a0p4": "unlocated scalac error",
    "e060a0p5": "unlocated scalac error",
    "e060a0p6": "unlocated scalac error",
}


def sample(group, always=frozenset()):
    """Rotate the position across triples of array depths so the tenth covers every position as well as every
    type form and depth; every tenth source probe in order, the probes written for a named cell (`named-*`) apart
    from that count; and every cell in `always`, which a table of the suite names."""
    matrix = [case for case in group if case[1][0] != "row"]
    # A probe whose pickles scalac's reader reads has that reader compiled for it: it is left to the whole form.
    probes = [case for case in group if case[1][0] == "row" and case[1][1].split()[0] != "fromtasty"]
    tenth = {case[0] for case in [case for case in probes if not case[0].startswith("named-")][::10]}
    return ([case for case in matrix
             if int(case[0][-1]) == (int(case[0][1:4]) * 3 + case[1][2]) % 10 or case[0] in always]
            + [case for case in probes if case[0] in tenth or case[0] in always])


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


# The batch the whole form observes again in two halves: the matrix's first, by the generator's order.
CHECKED_BATCH = "batch-0"


def depends_on_batch(root, batch, rows, observe):
    """The cells of `batch` whose observation (`rows`) is not the one each has when the batch is built as two halves;
    `observe(directory, cases)` measures a half."""
    middle = len(batch) // 2
    again = {}
    for i, half in enumerate((batch[:middle], batch[middle:])):
        if half:
            again |= observe(root / f"half-{i}", half)
    return sorted(key for key, _, _ in batch if again[key] != rows[key])


def batch_issue(key):
    return f"erasure: {key}: its observation depends on its batch"


def failed(row):
    return "compiler_failure" in row or "duplicate_member" in row


def payload(row):
    return {field: value for field, value in row.items() if field != "stages"}


def validate(key, row, oracle, meta):
    if "stages" in row:
        verify_stages(row["stages"])
        row = payload(row)
    if oracle and row.get("no_oracle") != NO_ORACLE.get(key):
        raise ValueError(f"{key}: no-oracle roster differs")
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
        elif mode == "fromtasty":
            exact_ids(key, {"build", "package", "pickles"}, row)
            read = row["pickles"]
            if [row["package"]] != args or not (read == "read" or (
                    isinstance(read, list) and read and all(isinstance(line, str) and line for line in read))):
                raise ValueError(f"{key}: invalid pickle observation")
            if oracle and read != "read":
                raise ValueError(f"{key}: scalac refuses its own pickle: {read}")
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


def known_line(key, ref, row, audit, digests=()):
    """`digests`: of scalac's whole row and of this compiler's, in a list that binds its lines to them."""
    fields = differences(ref, row)
    return "\t".join((key, classification(ref, row, fields), ",".join(sorted(fields)), code(ref), record_digest(ref),
                      *digests, json.dumps(row, ensure_ascii=False, separators=(",", ":")), audit.get(key, "-")))


def read_known(path, oracle, meta, audit, bindings=None, digests=None):
    """With `bindings`, the digests of scalac's whole rows, a line's own scalac digest must be the record's, and
    `digests` receives the line's digest of this compiler's row for the judge to compare."""
    known = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if bindings is not None:
            if len(parts) != 9:
                raise ValueError(f"{path}: the line of {parts[0]} lacks its observation digests")
            if parts[5] != bindings.get(parts[0]):
                raise ValueError(f"{path}: stale listed scalac observation for {parts[0]}")
            if not re.fullmatch("[0-9a-f]{64}", parts[6]):
                raise ValueError(f"{path}: invalid listed teq observation digest for {parts[0]}")
            digests[parts[0]] = parts[6]
            del parts[5:7]
        key, kind, fields, scalac_code, listed_against, text, audit_ids = parts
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


def self_tested(sample, timings=False):
    """The judge's plants. Imported here, off the path of a recording of scalac's side, whose witness counts the
    modules a function that ran names."""
    import option_probe
    import plant_counts
    from selftest import checked_selftest
    option_probe.SAMPLE = sample
    plant_counts.TIMINGS = timings
    checked_selftest(run, VERSION, sample)


# The witness of a run that records scalac's side (tests/support/record_inputs.Witness), started by `main`.
WITNESS = []


def witness():
    if not WITNESS:
        raise ValueError("a recording of scalac's side runs under its witness")
    return WITNESS[0]


def observation(measurement):
    """The file beside a measurement of scalac's side that holds the inputs its recording read."""
    return Path(str(measurement) + ".inputs.json")


def stamped(path):
    """This process's inputs and the measurement's, all digested by VERSION, or the stamp refused by name."""
    if not path.is_file():
        raise ValueError(f"{path.name[:-len('.inputs.json')]} holds no observation of its recording's inputs")
    witness().save(path)
    return record_inputs.stamp(json.loads(path.read_text()), VERSION, "tests/erasure/scalac.jsonl")


def compare(args, group, suite, work, check_runner=False, tables=None):
    """`tables`: the directory of named.tsv and port-cells.tsv, which the suite's own runs read closed."""
    meta = {k: m for k, m, _ in group}
    if len(group) != len(meta):
        raise ValueError("duplicate generated cell")
    if not group:
        raise ValueError("empty generated set")
    family = getattr(args, "family", "all")
    selected = [c for c in group if family == "all" or (c[1][0] == "row") == (family == "rows")]
    if args.tenth:
        selected = sample(selected, named.cells(tables) if tables else frozenset())
    if not selected:
        raise ValueError("empty selected set")
    # A run that judges tests the judge first; one that measures or writes a record has nothing to judge with yet.
    if check_runner and not (args.measure or args.write_oracle or args.write_known):
        self_tested(args.tenth, getattr(args, "timings", False))
    start = monotonic()
    ids = [k for k, _, _ in selected]
    side = "scalac" if args.oracle else "teq"
    version = VERSION | {"side": side, "sample": "tenth" if args.tenth else "whole"}
    if family != "all":
        version["family"] = family
        if family == "matrix":
            version["inputs"] = {path: sha for path, sha in VERSION["inputs"].items()
                                 if not path.startswith("tests/erasure/rows/")}

    def read(path, header, keys, oracle):
        return read_table(path, header, keys, lambda k, row: validate(k, row, oracle, meta[k]))

    times = {}
    depends, halves = [], None
    if args.check:
        rows = read(args.check, version, ids, args.oracle)
    else:
        matrix = [case for case in selected if case[1][0] != "row"]
        probes = [case for case in selected if case[1][0] == "row"]
        binary = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
        rows = {}
        census = normaliser_census.Census() if getattr(args, "census", False) else None
        with census.installed() if census else nullcontext():
            jar = producer(work) if matrix else None
            batched = [case for case in matrix if not fixtures(case[1])]
            batches = {f"batch-{at}": batched[at:at + 240] for at in range(0, len(batched), 240)}
            batches |= {f"alone-{case[0]}": [case] for case in matrix if fixtures(case[1])}
            for name, batch in batches.items():
                directory = work / name
                observed = measure(directory, batch, args.oracle, binary, os.environ["SL"], jar, times)
                write_table(directory / "observed.jsonl", version, observed)
                rows.update(observed)
                print(f"{side}: {len(rows)} of {len(selected)} cells measured", flush=True)
            # The suite's whole run judging this compiler (not a plant's judge) observes one batch again in two halves.
            if check_runner and not args.tenth and not args.oracle and not args.measure and CHECKED_BATCH in batches:
                begun = monotonic()
                checked = batches[CHECKED_BATCH]
                depends = depends_on_batch(work / "halves", checked, rows, lambda directory, cases: measure(
                    directory, cases, False, binary, os.environ["SL"], jar, {}))
                halves = (len(checked), len(depends), monotonic() - begun)
                print(f"batch check: {halves[0]} cells of {CHECKED_BATCH} observed again in two halves, "
                      f"{halves[1]} depend on their batch, {halves[2]:.1f} s", flush=True)
            if probes:
                observed = row_cases.collect(work / "rows", probes, args.oracle, os.environ["SL"], binary, times)
                write_table(work / "rows" / "observed.jsonl", version, observed)
                rows.update(observed)
        exact_ids("measurement", ids, rows)
        for key, row in rows.items():
            validate(key, row, args.oracle, meta[key])
        if census:
            problems, line = normaliser_census.judge(census, rows, normaliser_census.listed(suite / "census.tsv", meta),
                                                     side)
            print(line)
            if problems:
                for problem in problems:
                    print("FAIL " + problem)
                print(f"erasure: the census of the recorded streams is RED")
                return 1

    if args.write_oracle:
        count = stamped(observation(args.check))
        write_table(args.write_oracle, VERSION, rows)
        print(f"erasure: recorded {len(rows)} scalac cells, {sum('no_oracle' in r for r in rows.values())} no oracle; "
              f"the recording read {count} inputs of the tree, each digested")
        return 0

    capturing = not args.check and args.measure
    # A run of the suite binds each listed line to both whole rows; a self-test's scratch table has no stages.
    bound = getattr(args, "bound", False)
    record = rows if capturing and args.oracle else read(suite / "scalac.jsonl", VERSION, meta, True)
    if bound and not all("stages" in row for table in (record, rows) for row in table.values()):
        raise ValueError("a row lacks its program's stages")
    whole = rows
    # scalac's record names every cell but in a capture of one family, which is never written as the record.
    names = named.Named(tables, meta, {key: payload(row) for key, row in record.items()}) \
        if tables and not (capturing and args.oracle and family != "all") else None
    if args.oracle:
        oracle = record
    else:
        oracle, rows = ({key: payload(row) for key, row in table.items()} for table in (record, rows))
    if not args.check:
        right = [t for k, t in times.items() if "no_oracle" not in oracle[k] and
                 (rows[k] == oracle[k] if args.oracle else not differences(oracle[k], rows[k]))]
        print(f"bounds: {LIMITS['build']} s a build, {LIMITS['cell']} s a program; "
              f"slowest right cell (including its batch build) {max(right, default=0):.3f} s")
        print("slowest cells (a row's own build and run, a matrix cell's batch build and read): " + ", ".join(
            f"{key} {seconds:.2f} s" for key, seconds in sorted(times.items(), key=lambda item: -item[1])[:3]))
    if capturing:
        write_table(args.measure, version, whole)
        if args.oracle:
            witness().save(observation(args.measure))
            stamped(observation(args.measure))
        print(f"erasure: {len(rows)} of {len(ids)} cells recorded with {side}, "
              f"{sum('no_oracle' in oracle[k] for k in rows)} no oracle, {monotonic() - start:.1f} s")
        return 0

    audit = {} if args.oracle else row_cases.audit_rows(suite / "rows.tsv")
    if args.write_known:
        valid = {k: r for k, r in rows.items() if "no_oracle" not in oracle[k] or failed(r)}
        lines = [known_line(k, oracle[k], row, audit, (digest(record[k]), digest(whole[k])))
                 for k, row in sorted(valid.items()) if differences(oracle[k], row)]
        args.write_known.write_text(LIST_HEADER + "\n" + "\n".join(lines) + "\n")
        print(f"erasure: recorded {len(lines)} known differences, {sum('no_oracle' in oracle[k] for k in rows)} no oracle")
        return 0
    listed = {}
    known = {} if args.oracle else read_known(
        suite / "known.tsv", oracle, meta, audit, {k: digest(row) for k, row in record.items()} if bound else None, listed)
    tally, issues = judge(oracle, rows, known, args.oracle)
    issues += [batch_issue(key) for key in depends]
    for key in sorted(listed.keys() & rows.keys()):
        observed = digest(whole[key])
        if observed != listed[key]:
            issues.append(f"{key}: stale teq observation: expected {listed[key]}, observed {observed}")
    reasons = Counter(oracle[k]["no_oracle"] for k in rows if "no_oracle" in oracle[k])
    if reasons:
        print("no oracle: " + ", ".join(f"{reason} ({count})" for reason, count in sorted(reasons.items())))
    for key, actual in rows.items():
        if "compiler_failure" in actual:
            print(f"{key}: {actual['compiler_failure']} ({'listed' if key in known else 'unlisted'})")
    for issue in issues:
        print("FAIL " + issue)
    if names and not args.oracle:
        print("\n".join(names.report(oracle, rows)))
    if args.oracle:
        summary = f"scalac {SCALA}, {len(rows) - len(issues)} of {len(rows)} cells match the record"
    else:
        summary = (f"{len(rows)} cells, {tally['equal']} equal, {len(known.keys() & rows.keys())} listed, "
                   f"{tally['joint refusals']} jointly refused ({tally['refused alike']} refused alike)")
    summary += f", {tally['no oracle']} no oracle"
    if halves:
        summary += f", {halves[0]} cells observed again in two halves"
    print(f"erasure: {summary}; {monotonic() - start:.1f} s {'RED' if issues else 'GREEN'}")
    return int(bool(issues))


def run(args, group, suite, work, check_runner=False, tables=None):
    try:
        return compare(args, group, suite, work, check_runner, tables)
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
    parser.add_argument("--timings", action="store_true", help="print the seconds of each plant of the self-test")
    parser.add_argument("--verify-record", action="store_true",
                        help="verify that scalac.jsonl's header digests the inputs as they are, and end")
    args = parser.parse_args()
    if args.write_oracle or args.write_known:
        if not args.check or args.tenth or args.family != "all" or args.oracle != bool(args.write_oracle):
            parser.error("writing requires a complete checked measurement of the corresponding compiler")
    if args.verify_record and (args.measure or args.check or args.write_oracle or args.write_known or args.self_test):
        parser.error("--verify-record runs alone")
    if args.oracle and args.measure and args.tenth:
        print("FAIL erasure: --oracle --measure records scalac's side whole: it does not take --tenth")
        return 1
    # A run that records scalac's side writes the record; every other run judges with it, or with what it binds.
    if not (args.oracle and (args.measure or args.write_oracle)):
        try:
            count = record_inputs.verify(HERE / "scalac.jsonl", VERSION, AGAIN)
        except (ValueError, OSError) as error:
            print(f"FAIL erasure: {error}")
            return 1
        if args.verify_record:
            print(f"erasure: tests/erasure/scalac.jsonl is bound to its {count} inputs")
            return 0
    if args.self_test:
        self_tested(args.tenth, getattr(args, "timings", False))
        return 0
    args.bound = True
    args.census = True
    if args.oracle and (args.measure or args.write_oracle):
        WITNESS.append(record_inputs.Witness(HERE.parents[1]).start())
    group = [*cases(), *row_cases.cases()]
    if args.work:
        args.work.mkdir(parents=True)
        return run(args, group, HERE, args.work.resolve(), check_runner=True, tables=HERE)
    with TemporaryDirectory(prefix="teq-erasure.") as root:
        return run(args, group, HERE, Path(root), check_runner=True, tables=HERE)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"FAIL erasure: {error}")
