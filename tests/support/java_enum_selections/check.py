"""Compare the three enum clients' companion selections with scalac 3.8.4's kept records.

--keep-oracle takes the scalac-built fixture from jar_of java-enum-lib.
Both it and --check take teq, a fresh output directory, scala-library and jar_of scala-java-time.
--self-test runs the planted comparisons alone.
"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import hashlib
from io import StringIO
from itertools import zip_longest
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
sys.path.insert(0, str(TESTS / "tasty/representation"))
from oracle import enc_nodes, name_display

VERSION = "Scala compiler version 3.8.4 -- Copyright 2002-2026, LAMP/EPFL"
ORACLE = HERE / "oracle.tsv"
PENDING = HERE / "pending.tsv"
COLOR_JAR = HERE / "java-enum-lib.jar"
CLIENTS = (("time", "TimeDefinitionClient", "UTC"), ("jar", "ColorClient", "Red"),
           ("product", "ColorClient", "Red"))
CELLS = [f"{upstream}/{client}.{member}" for upstream, client, case in CLIENTS
         for member in ("values", "valueOf", case)]


def selections(nodes):
    applied = {children[0] for _, tag, _, children, _ in nodes.values() if tag == "APPLY"}
    result = {}
    for addr, (_, tag, _, _, fields) in nodes.items():
        if tag in ("SELECT", "SELECTin"):
            name = fields["name"]
            result.setdefault(name_display(name), []).append([addr in applied, tag, name])
    return result


def sample(teq, out, library, time_jar, color_jar, recording):
    product = out / "upstream"
    subprocess.run([teq, "compiler", "build", "--target", "jvm", "--products", product,
                    "--classpath", library, TESTS / "modules/java_enum_product/a/Color.scala"], check=True)
    records = {}
    skipped = set()
    classpaths = {"time": time_jar, "jar": color_jar, "product": product}
    for upstream, client, case in CLIENTS:
        cp = classpaths[upstream]
        if not recording and upstream == "time" and not cp.is_file():
            print(f"skip time/{client}: scala-java-time not in the coursier cache ({cp}); the run fails")
            skipped.update(f"{upstream}/{client}.{m}" for m in ("values", "valueOf", case))
            continue
        if not cp.exists():
            raise FileNotFoundError(cp)
        src = HERE / (client + ".scala")
        dest = out / upstream
        dest.mkdir()
        if recording:
            platform = ["--js"] if upstream == "time" else []
            subprocess.run(["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false", *platform,
                            "--workspace", dest / "ws", "--classpath", cp, "-d", dest, src], check=True)
        else:
            subprocess.run([teq, "compiler", "check", "--products", dest, "--classpath", cp, src], check=True)
        dump = dest / (client + ".nodes")
        with dump.open("w") as output:
            subprocess.run([teq, "tasty", "--nodes", dest / (client + ".tasty")], check=True, stdout=output)
        nodes, _ = enc_nodes(dump)
        found = selections(nodes)
        for member in ("values", "valueOf", case):
            records[f"{upstream}/{client}.{member}"] = found.get(member, [])
    return records, skipped


def oracle_records(text):
    lines = text.splitlines()
    if not lines or lines[0] != "# " + VERSION:
        raise ValueError(f"{ORACLE.name}: expected {VERSION}")
    records = {}
    for line in lines[1:]:
        cell, value = line.split("\t")
        rows = json.loads(value)
        if cell not in CELLS or cell in records or not isinstance(rows, list) or len(rows) != 1:
            raise ValueError(f"{ORACLE.name}: unexpected, duplicate or malformed record: {line}")
        applied, tag, name = rows[0]
        if type(applied) is not bool or tag not in ("SELECT", "SELECTin") or name_display(name) != cell.split(".")[-1]:
            raise ValueError(f"{ORACLE.name}: malformed selection: {line}")
        records[cell] = rows
    if missing := set(CELLS) - records.keys():
        raise ValueError(f"{ORACLE.name}: missing record: {sorted(missing)}")
    return records


def pending_records(text):
    records = {}
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            raise ValueError(f"{PENDING.name}: malformed line: {line}")
        cell, reason, oracle, observed = fields
        if (cell not in CELLS or cell in records or not reason.strip()
                or not all(re.fullmatch("[0-9a-f]{64}", d) for d in (oracle, observed))):
            raise ValueError(f"{PENDING.name}: malformed or duplicate line: {line}")
        records[cell] = reason, oracle, observed
    return records


def digest(record):
    return hashlib.sha256(json.dumps(record, separators=(",", ":")).encode()).hexdigest()


def verdict(ref, got, listed):
    if got is None:
        return "missing record"
    if ref == got:
        return "listed and passes now" if listed else "PASS"
    if not listed:
        return "unlisted difference"
    if listed[1:] != (digest(ref), digest(got)):
        return "changed difference"
    return "LISTED"


def check(expected, actual, pending, skipped):
    counts = Counter()
    for cell, ref in expected.items():
        if cell in skipped:
            continue
        got, listed = actual.get(cell), pending.get(cell)
        result = verdict(ref, got, listed)
        if result in ("PASS", "LISTED"):
            counts[result] += 1
            print(f"{result} {cell}" + (f": {listed[0]}" if listed else ""))
        else:
            counts["FAIL"] += 1
            print(f"FAIL {cell}: {result}")
        if ref != got:
            for i, (want, found) in enumerate(zip_longest(ref, got or []), 1):
                if want != found:
                    print(f"  first difference at selection {i}: scalac {json.dumps(want)}, teq {json.dumps(found)}")
                    break
    print(f"java-enum-selections: {counts['PASS']} passed, {counts['LISTED']} listed, "
          f"{counts['FAIL']} failed, {len(skipped)} skipped")
    # A gate line never passes by skipping: a cell not sampled (its jar absent) fails the run, named above.
    return int(bool(counts["FAIL"]) or bool(skipped))


def keep_oracle(teq, out, library, time_jar, color_jar):
    version = subprocess.check_output(["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false",
                                       "--scalac-option=-version", "--workspace", out / "version",
                                       HERE / "ColorClient.scala"], stderr=subprocess.STDOUT, text=True).strip()
    records, _ = sample(teq, out, library, time_jar, color_jar, True)
    text = "# " + version + "\n" + "".join(f"{cell}\t{json.dumps(rows)}\n" for cell, rows in records.items())
    oracle_records(text)
    # Keep the scalac-built classpath for a cold gate, independent of the packaging time.
    with ZipFile(color_jar) as src, ZipFile(out / COLOR_JAR.name, "w") as dst:
        for name in sorted(src.namelist()):
            dst.writestr(ZipInfo(name), src.read(name), compress_type=ZIP_DEFLATED)
    COLOR_JAR.write_bytes((out / COLOR_JAR.name).read_bytes())
    ORACLE.write_text(text)
    print(f"java-enum-selections: kept {len(records)} cells from {version}")


def self_test():
    unsigned = [False, "SELECT", ["UTF8", "values"]]
    signed = [True, "SELECTin", ["SIGNED", ["UTF8", "values"], [], ["UTF8", "Color[]"]]]
    cell = CELLS[0]
    ref, got = {cell: [signed]}, {cell: [unsigned, unsigned]}
    row = f"{cell}\tplanted\t{digest(ref[cell])}\t{digest(got[cell])}"
    listed = pending_records(row)
    counts = Counter()

    def plant(kind, expected, actual, pending, status, line):
        with redirect_stdout(StringIO()) as log:
            result = check(expected, actual, pending, set())
        if result != status or line not in log.getvalue().splitlines():
            raise ValueError(f"self-test missed {kind}: {log.getvalue()}")
        counts[kind] += 1

    plant("passing-listed", ref, ref, listed, 1, f"FAIL {cell}: listed and passes now")
    # The first differing selection stays the same for every change to the second.
    for changed in ([True, unsigned[1], unsigned[2]], [False, "SELECTin", unsigned[2]],
                    [False, "SELECT", signed[2]]):
        plant("changed-observation", ref, {cell: [unsigned, changed]}, listed, 1, f"FAIL {cell}: changed difference")
    plant("changed-oracle", {cell: [unsigned]}, got, listed, 1, f"FAIL {cell}: changed difference")
    plant("missing-record", ref, {}, listed, 1, f"FAIL {cell}: missing record")
    try:
        oracle_records("# " + VERSION + "\n" + cell + "\t" + json.dumps(ref[cell]))
    except ValueError as error:
        if "missing record" not in str(error):
            raise
        counts["missing-record"] += 1
    else:
        raise ValueError("self-test accepted a missing oracle record")
    plant("unlisted", ref, got, {}, 1, f"FAIL {cell}: unlisted difference")
    try:
        pending_records(row + "\textra")
    except ValueError:
        counts["malformed-line"] += 1
    else:
        raise ValueError("self-test accepted a malformed pending line")
    values = (0, "SELECT", None, [], {"name": ["UTF8", "values"]})
    other = (0, "SELECT", None, [], {"name": ["UTF8", "other"]})
    before = selections({1: values, 2: values, 3: other})
    after = selections({3: other, 1: values, 2: values})
    if before != after:
        raise ValueError("self-test: reordering unrelated selections changed a record")
    plant("reordered", ref, {cell: after["values"]}, listed, 0, f"LISTED {cell}: planted")
    print("java-enum-selections self-test:", " ".join(f"{k}={v}" for k, v in counts.items()))


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--keep-oracle", type=Path, metavar="COLOR_JAR")
    parser.add_argument("teq")
    parser.add_argument("out", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("time_jar", type=Path)
    args = parser.parse_args()
    self_test()
    out = args.out.resolve()
    out.mkdir(parents=True)
    if args.keep_oracle:
        keep_oracle(args.teq, out, args.library, args.time_jar, args.keep_oracle)
        return 0
    expected = oracle_records(ORACLE.read_text())
    pending = pending_records(PENDING.read_text())
    actual, skipped = sample(args.teq, out, args.library, args.time_jar, COLOR_JAR, False)
    return check(expected, actual, pending, skipped)


if __name__ == "__main__":
    sys.exit(main())
