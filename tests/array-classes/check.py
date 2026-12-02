"""The scalac record and the exact departures admitted by known.tsv."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from observe import BUILT, SCALA
from compiler_failure import valid_failure
from refusals import same_build, validate_error
from matrix_records import exact_ids, parse, read_table, record_digest
import program_observation
import record_inputs
from transcript import digest, payload


HERE = Path(__file__).resolve().parent
FIELDS = ("build", "class", "descriptor", "call", "operation", "output", "status")
MARKED = ("class", "descriptor", "call", "operation")
KINDS = ("producer", "consumer", "both", "other")
VERSION = {"format": 5, "scalac": SCALA, "inputs": record_inputs.digests(HERE)}
AGAIN = "tests/array-classes/run.sh --oracle --results DIR --jobs 4 --install tests/array-classes/scalac.jsonl"
LIST_HEADER = "# id\tkind\trow title (other)\tscalac code\tscalac record digest\tscalac sha256\tteq sha256\tobserved fields"


def validate(row, oracle=False):
    if not isinstance(row, dict):
        raise ValueError("expected a record object")
    exact_ids("record fields", FIELDS, row)
    if not isinstance(row["output"], str):
        raise ValueError("invalid output")
    if not row["build"] or type(row["status"]) != int or row["status"] < 0:
        raise ValueError("invalid build or exit status")
    for k in MARKED:
        if row[k] is not None and not isinstance(row[k], str):
            raise ValueError(f"invalid {k}")
    if row["build"] == BUILT:
        if not row["descriptor"] or not row["call"] or row["operation"] is None:
            raise ValueError("missing descriptor, call or operation")
    else:
        error = row["build"]
        if not oracle and valid_failure(error):
            if row["status"] != 1 or row["output"] or any(row[k] is not None for k in MARKED):
                raise ValueError("invalid compiler failure")
            return
        validate_error(error, oracle)
        if (not re.fullmatch(r"[MCP][\d_]+\.scala", error["file"])
                or row["status"] != 1 or row["output"]
                or any(row[k] is not None for k in MARKED)):
            raise ValueError("invalid refusal")


def verify_stages(row):
    program_observation.verify_stages(row["stages"])


def read_oracle(path, ids, digests=None):
    """scalac's rows by cell, without their stages. `digests` receives the digest of each row's observation, and
    then every row must hold its stages."""
    def check(key, row):
        if "stages" in row:
            verify_stages(row)
        elif digests is not None:
            raise ValueError("scalac's stages are missing")
        validate(payload(row), oracle=True)

    rows = read_table(path, VERSION, ids, check)
    if digests is not None:
        digests.update((key, digest(row)) for key, row in rows.items())
    return {key: payload(row) for key, row in rows.items()}


def delta(a, b):
    return {k: b[k] for k in FIELDS if not (same_build(a[k], b[k]) if k == "build" else a[k] == b[k])}


def oracle_code(row):
    return row["build"].get("id") if isinstance(row["build"], dict) else None


def kind(a, b):
    if not delta(a, b):
        return "equal"
    if valid_failure(b["build"]):
        return b["build"]
    if not a["class"] or not b["class"]:
        return "other"
    producer = a["class"] != b["class"]
    # A runtime module's static forwarder and the companion/Java dispatch differences
    # have their own rows. A different enclosing descriptor still changes the consumer.
    left, right = a["operation"], b["operation"]
    factory = "scala/IArray$package$IArray$.apply:(Lscala/collection/immutable/Seq;Lscala/reflect/ClassTag;)Ljava/lang/Object;"
    show = "scala/runtime/jvm$package$.arraysToString:(Ljava/lang/Object;)Ljava/lang/String;"
    left_calls, right_calls = ([op.partition(" ")[2] for op in operations.split(" + ") if op.startswith("invoke")]
                              for operations in (left, right))
    dispatch = left_calls.count(factory) != right_calls.count(factory) or (show in left_calls) != (show in right_calls)

    def target(op):
        return re.sub(r"invoke(?:virtual|static) scala/runtime/ScalaRunTime\$?\.", "runtime.", op)

    consumer = a["descriptor"] != b["descriptor"] or (not dispatch and target(left) != target(right))
    if consumer:
        return "both" if producer else "consumer"
    return "producer" if producer else "other"


def read_known(path, cells, oracle, bindings=None, digests=None):
    """With `bindings`, the digests of scalac's observations, a line's own scalac digest must be the record's, and
    `digests` receives the line's digest of this compiler's observation for the judge to compare."""
    known = {}
    for num, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) == 8:
            key = parts[0]
            if bindings is not None:
                if key not in bindings:
                    raise ValueError(f"{path}:{num}: unknown bound cell {key}")
                if parts[5] != bindings[key]:
                    raise ValueError(f"{path}:{num}: stale listed scalac observation for {key}")
                if not re.fullmatch("[0-9a-f]{64}", parts[6]):
                    raise ValueError(f"{path}:{num}: invalid listed teq observation digest for {key}")
                digests[key] = parts[6]
            parts = [*parts[:5], parts[7]]
        elif bindings is not None:
            raise ValueError(f"{path}:{num}: missing observation digests")
        if len(parts) != 6:
            raise ValueError(f"{path}:{num}: expected id, kind, title, scalac code, record digest and observed fields")
        key, label, title, code, listed_against, observed = parts
        if key not in cells or key in known:
            raise ValueError(f"{path}:{num}: unknown or duplicate {key}")
        if listed_against != record_digest(oracle[key]):
            raise ValueError(f"{path}:{num}: scalac's record of {key} changed since the cell was listed")
        if code != (oracle_code(oracle[key]) or "-"):
            raise ValueError(f"{path}:{num}: corrupt scalac code for {key}")
        patch = parse(observed)
        base = oracle[key] | patch
        validate(base)
        if not patch or delta(oracle[key], base) != patch or kind(oracle[key], base) != label:
            raise ValueError(f"{path}:{num}: inconsistent known fields or classification for {key}")
        if (label not in KINDS and not valid_failure(label)) or (label == "other") != bool(title):
            raise ValueError(f"{path}:{num}: invalid kind or row title")
        known[key] = (label, base)
    return known


def successful(row):
    return row["build"] == BUILT and row["status"] == 0


def marked_kind(cell, reference, row):
    # The marked-use map measured the focus descriptor only on a method-parameter use.
    # Its original cohorts stay countable as the gate checks the descriptor on every use.
    # The call reference is that descriptor as the call site names it, and goes with it.
    if reference["build"] != BUILT or row["build"] != BUILT:
        return "other"
    if cell.consumer != "method parameter":
        row = row | {"descriptor": reference["descriptor"], "call": reference["call"]}
    return kind(reference, row)


def class_control(cell, reference, baseline):
    return (cell.kind == "class" and successful(reference) and successful(baseline)
            and reference["output"] != baseline["output"])


def baseline_counts(cells, oracle, baseline):
    counts = Counter()
    for k, cell in cells.items():
        label, base = baseline[k]
        reference = oracle[k]
        scope = marked_kind(cell, reference, base)
        counts[label] += 1
        counts["wrong allocation classes"] += label in ("producer", "both")
        counts["consumer-only at marked use"] += scope == "consumer"
        counts["equal at marked use"] += scope == "equal"
        counts["class-value controls"] += class_control(cell, reference, base)
        counts["jointly successful"] += successful(reference) and successful(base)
    return counts


def check_cell(key, cell, oracle, baseline, actual, counts):
    base_kind = kind(oracle, baseline)
    actual_kind = kind(oracle, actual)
    marked = marked_kind(cell, oracle, baseline)
    problems = []
    if base_kind in ("producer", "both"):
        counts["corrected allocation classes"] += actual["class"] == oracle["class"]
    if marked == "consumer":
        counts["marked-use consumers fully equal"] += actual_kind == "equal"
    if marked == "equal" and marked_kind(cell, oracle, actual) != "equal":
        counts["newly unequal at marked use"] += 1
        problems.append(f"{key}: newly unequal at marked use")
    if class_control(cell, oracle, baseline):
        counts["class-value controls equal"] += actual_kind == "equal"
    if successful(oracle) and successful(baseline) and not successful(actual):
        counts["newly failing"] += 1
        problems.append(f"{key}: jointly successful cell now fails")
    if base_kind == "equal" and actual_kind != "equal":
        counts["newly unequal"] += 1
        problems.append(f"{key}: newly unequal")
    elif base_kind != "equal" and actual_kind == "equal":
        counts["became equal"] += 1
        problems.append(f"{key}: became equal, take it out of known.tsv")
    elif base_kind != actual_kind:
        problems.append(f"{key}: unexpected classification {actual_kind}, listed {base_kind}")
    for field, observed in delta(baseline, actual).items():
        problems.append(f"{key} {field}: expected {baseline[field]!r}, observed {observed!r}")
    return problems


def read_shard(path, keys, header):
    if not path.is_file():
        raise ValueError(f"missing shard {path.name}")
    with path.open() as f:
        actual = parse(f.readline())
        if actual != header:
            raise ValueError(f"{path}: shard version or run differs")
        rows = parse(f.read())
    exact_ids(str(path), keys, rows)
    for key, row in rows.items():
        try:
            if header.get("observation"):
                verify_stages(row)
            validate(payload(row), oracle=header["oracle"])
        except ValueError as e:
            raise ValueError(f"{path}:{key}: {e}") from e
    return rows


def audit_rows():
    """The audit rows of tests/erasure/rows.tsv by the cell each names. A listed line's title carries the rows
    of its cell, each in parentheses, where tests/erasure/audit.py reads them."""
    by_cell = defaultdict(list)
    with (HERE.parent / "erasure/rows.tsv").open(newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            for field in ("cell", "second cell"):
                by_cell[row[field]].append(row["row"])
    return by_cell


def write_list(path, cells, oracle, scalac_digests, measured):
    """The list of differences: a line carries scalac's observation digest and this compiler's beside the fields
    that differ."""
    lines = [LIST_HEADER]
    audit = audit_rows()
    for key, actual in sorted(measured.items()):
        ref = oracle[key]
        label = kind(ref, actual)
        if label != "equal":
            cell = cells[key]
            title = ""
            if label == "other":
                title = f"{cell.maker} — {cell.consumer} on {cell.shape}" + "".join(f" ({r})" for r in sorted(audit.get(key, ())))
            elif key in audit:
                raise ValueError(f"{key}: an audit row names a cell whose line has no title")
            patch = json.dumps(delta(ref, actual), ensure_ascii=False, separators=(",", ":"))
            lines.append("\t".join((key, label, title, oracle_code(ref) or "-", record_digest(ref),
                                    scalac_digests[key], digest(actual), patch)))
    temporary = path.with_name(path.name + ".new")
    temporary.write_text("\n".join(lines) + "\n")
    temporary.replace(path)
    return len(lines) - 1
