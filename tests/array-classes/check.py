"""The scalac record and the exact departures admitted by known.tsv."""
from collections import Counter
import hashlib
from pathlib import Path
import re

from observe import BUILT, SCALA
from compiler_failure import valid_failure
from refusals import same_build, validate_error
from matrix_records import exact_ids, parse, read_table, record_digest


HERE = Path(__file__).resolve().parent
FIELDS = ("build", "class", "descriptor", "operation", "output", "status")
KINDS = ("producer", "consumer", "both", "other")
VERSION = {"format": 3, "scalac": SCALA, "generator": hashlib.sha256((HERE / "generate.py").read_bytes()).hexdigest()}


def validate(row, oracle=False):
    if not isinstance(row, dict):
        raise ValueError("expected a record object")
    exact_ids("record fields", FIELDS, row)
    if not isinstance(row["output"], str):
        raise ValueError("invalid output")
    if not row["build"] or type(row["status"]) != int or row["status"] < 0:
        raise ValueError("invalid build or exit status")
    for k in ("class", "descriptor", "operation"):
        if row[k] is not None and not isinstance(row[k], str):
            raise ValueError(f"invalid {k}")
    if row["build"] == BUILT:
        if not row["descriptor"] or row["operation"] is None:
            raise ValueError("missing descriptor or operation")
    else:
        error = row["build"]
        if not oracle and valid_failure(error):
            if row["status"] != 1 or row["output"] or any(row[k] is not None for k in ("class", "descriptor", "operation")):
                raise ValueError("invalid compiler failure")
            return
        validate_error(error, oracle)
        if (not re.fullmatch(r"[MCP][\d_]+\.scala", error["file"])
                or row["status"] != 1 or row["output"]
                or any(row[k] is not None for k in ("class", "descriptor", "operation"))):
            raise ValueError("invalid refusal")


def read_oracle(path, ids):
    return read_table(path, VERSION, ids, lambda key, row: validate(row, oracle=True))


def delta(a, b):
    return {k: b[k] for k in FIELDS if not (same_build(a[k], b[k]) if k == "build" else a[k] == b[k])}


def oracle_code(row):
    return row["build"].get("id") if isinstance(row["build"], dict) else None


def kind(cell, a, b):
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
    factory = "IArray$.apply:(Lscala/collection/immutable/Seq;Lscala/reflect/ClassTag;)"
    dispatch = ((cell.consumer == "qualified companion apply" and left.count(factory) != right.count(factory))
                or (cell.consumer == "Arrays.toString" and ("arraysToString:" in left) != ("arraysToString:" in right)))

    def target(op):
        return re.sub(r"invoke(?:virtual|static) scala/runtime/ScalaRunTime\$?\.", "runtime.", op)

    consumer = a["descriptor"] != b["descriptor"] or (not dispatch and target(left) != target(right))
    if consumer:
        return "both" if producer else "consumer"
    return "producer" if producer else "other"


def read_known(path, cells, oracle):
    known = {}
    for num, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("#"):
            continue
        parts = line.split("\t")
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
        if not patch or delta(oracle[key], base) != patch or kind(cells[key], oracle[key], base) != label:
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
    if reference["build"] != BUILT or row["build"] != BUILT:
        return "other"
    if cell.consumer != "method parameter":
        row = row | {"descriptor": reference["descriptor"]}
    return kind(cell, reference, row)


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
    base_kind = kind(cell, oracle, baseline)
    actual_kind = kind(cell, oracle, actual)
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
            validate(row, oracle=header["oracle"])
        except ValueError as e:
            raise ValueError(f"{path}:{key}: {e}") from e
    return rows
