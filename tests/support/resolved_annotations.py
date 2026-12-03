"""The resolved annotations' evidence harness, part (1) of the programme (tests/resolved-annotations/README.md): each
cell's record, held to scalac 3.8.4's on its target, this compiler's legs at one and eight workers. Run through
recorded-table.sh's `table_judge`.

A record is (status, diagnostics): `ok` (exit 0) or `refused` (exit 1), and every diagnostic in the order printed as
[level, file, line, column, message lines]. The column is the caret's one-based start, the message whole: scalac's by
the typing harness's reader of its boxes (`scalac_diagnostics`, tests/scala3-typing/harness.py), this compiler's from
its own `--diagnostics` records through the reporter contract's reader (`teq_record`). A run that ends otherwise is
`abnormal`: an exit status other than 0 and 1, a bound reached, a panic, or a refusal from which no diagnostic was
read (an empty observation). An abnormal run is never recorded (--record refuses it), never matches scalac's record
and is refused where a pending row holds one.

scalac's message codes (`[E007]`) are no part of a leg: this compiler prints none. They are the cell `error-codes`
apart, scalac's codes of every case on the JVM against this compiler's, listed.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "resolved-annotations"
sys.path.insert(0, str(HERE.parents[0] / "scala3-typing"))
from harness import scalac_diagnostics  # noqa: E402
from reporter_contract import teq_record as contract_teq_record  # noqa: E402

TARGETS = ("jvm", "js")
LEGS = tuple(f"teq-{t}-{n}" for t in TARGETS for n in (1, 8))
ORACLE_HEADER = "scalac status"
BOUND = 180
CODES_CELL = "error-codes"
CODES_REASON = "this compiler prints no message codes (scalac's [E...]); not this programme's"
SCALAC_CODE = re.compile(r"^-- \[(E\d+)\] ", re.M)
LEVELS = {"Error": "error", "Warning": "warning", "Migration Warning": "warning", "Info": "info"}


class Case:
    def __init__(self, row):
        self.name, self.origin, self.listed = (row + [""] * 3)[:3]

    def source(self):
        return HERE / "cases" / f"{self.name}.scala"


def cases():
    rows = [line.split("\t") for line in (HERE / "cases.tsv").read_text().splitlines() if line and not line.startswith("#")]
    found = [Case(r) for r in rows]
    if not found:
        raise ValueError("resolved-annotations: cases.tsv lists no case")
    return found


def abnormal(code, text, diags):
    """Whether a run's record cannot stand for a verdict: an exit other than 0 and 1, a panic, or a refusal with no
    error read from it."""
    return code not in (0, 1) or "panicked" in text or (code == 1 and not any(d[0] == "error" for d in diags))


def scalac_record(text, code):
    """(status, diagnostics) from scala-cli's output, by the typing harness's reader of scalac's boxes."""
    diags = [[LEVELS.get(level, level.lower()), file, line, col, list(msg)] for level, file, line, col, msg in scalac_diagnostics(text)]
    if abnormal(code, text, diags):
        return "abnormal", {"exit": code, "tail": text.strip()[-300:]}
    return ("refused" if code else "ok"), diags


def teq_record(text, code, records):
    """(status, diagnostics) from this compiler's `--diagnostics` records, by the reporter contract's reader."""
    diags = [list(d) for d in contract_teq_record(text, code if code is not None else -1, records, 1)["diagnostics"]]
    if code is None or abnormal(code, text, diags):
        return "abnormal", {"exit": code, "tail": text.strip()[-300:]}
    return ("refused" if code else "ok"), diags


def run(args, cwd, env=None):
    try:
        p = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=BOUND, env=env)
    except subprocess.TimeoutExpired:
        return None, ""
    return p.returncode, p.stdout


SCALAC_CODES = {}
TEQ_CODES = {}


def observe_scalac(root, case, target):
    work = root / case.name / f"scalac-{target}"
    work.mkdir(parents=True)
    (work / "P.scala").write_text(case.source().read_text())
    args = ["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false", "--jvm", "system", "-q", "--offline",
            "--color", "never", "--workspace", str(work / "ws"), "P.scala", "-deprecation"]
    if target == "js":
        args.append("--js")
    code, out = run(args, work)
    status, diags = scalac_record(out, code)
    if status == "abnormal":
        raise ValueError(f"{case.name}: scalac on {target} ended abnormally: {diags}")
    if target == "jvm":
        SCALAC_CODES[case.name] = SCALAC_CODE.findall(out)
    return status, json.dumps(diags)


def observe_teq(root, case, leg):
    _, target, threads = leg.split("-")
    work = root / case.name / leg
    work.mkdir(parents=True)
    (work / "P.scala").write_text(case.source().read_text())
    env = dict(os.environ, TEQ_THREADS=threads, NO_COLOR="1")
    args = [os.environ["RA_TEQ"], "compiler", "check", "P.scala", "--threads", threads, "--deprecation",
            "--diagnostics", "diag.jsonl"]
    if target == "jvm":
        args += ["--target", "jvm", "--classpath", os.environ["RA_LIBRARY"]]
    code, out = run(args, work, env)
    records = (work / "diag.jsonl").read_text().splitlines() if (work / "diag.jsonl").exists() else []
    status, diags = teq_record(out, code, records)
    if leg == "teq-jvm-1":
        TEQ_CODES[case.name] = SCALAC_CODE.findall(out)
    return status, json.dumps(diags)


def recorded(root, recording, expected, skipped):
    for case in cases():
        for target in TARGETS:
            oracle = observe_scalac(root, case, target) if recording else expected[case.name, f"scalac-{target}"]
            yield case.name, f"scalac-{target}", oracle, oracle, ""
            for leg in (l for l in LEGS if l.split("-")[1] == target):
                actual = observe_teq(root, case, leg)
                if recording and actual[0] == "abnormal":
                    raise ValueError(f"{case.name} {leg}: an abnormal run is never recorded: {actual[1][:300]}")
                yield case.name, leg, oracle, actual, case.listed if actual != tuple(oracle) else ""
    names = [c.name for c in cases()]
    codes_oracle = ("codes", json.dumps([[n, SCALAC_CODES.get(n, [])] for n in names])) if recording else expected[CODES_CELL, "scalac-jvm"]
    yield CODES_CELL, "scalac-jvm", codes_oracle, codes_oracle, ""
    codes_actual = ("codes", json.dumps([[n, TEQ_CODES.get(n, [])] for n in names]))
    yield CODES_CELL, "teq-jvm-1", codes_oracle, codes_actual, CODES_REASON if codes_actual != tuple(codes_oracle) else ""


def validate_pending(expected, pending):
    """Before any leg is judged: a case set and a leg set that are not empty; every expected row of this compiler's
    legs equal to its target's scalac row (a wrong teq row cannot override scalac's); no pending row holding an
    abnormal run; and a listed leg's row its case's own reason (cases.tsv), never a word written beside it."""
    by_name = {c.name: c for c in cases()}
    if not expected:
        raise ValueError("expected.tsv: no legs")
    for name in by_name:
        for target in TARGETS:
            want = expected.get((name, f"scalac-{target}"))
            if want is None:
                continue
            for leg in (l for l in LEGS if l.split("-")[1] == target):
                if (name, leg) in expected and expected[name, leg] != want:
                    raise ValueError(f"expected.tsv: {name} {leg}: its row is not its target's scalac row")
    if (CODES_CELL, "teq-jvm-1") in expected and expected[CODES_CELL, "teq-jvm-1"] != expected.get((CODES_CELL, "scalac-jvm")):
        raise ValueError(f"expected.tsv: {CODES_CELL} teq-jvm-1: its row is not scalac's")
    for (name, leg), (row, *rest) in pending.items():
        if rest and rest[0] == "abnormal":
            raise ValueError(f"pending.txt: {name} {leg}: an abnormal run is never a listed difference")
        if name == CODES_CELL:
            if row != CODES_REASON:
                raise ValueError(f"pending.txt: {name} {leg}: its row {row!r} is not the cell's reason")
            continue
        case = by_name.get(name)
        if case is None or not case.listed or row != case.listed:
            raise ValueError(f"pending.txt: {name} {leg}: its row {row!r} is not the case's listed reason")


def selftest(root):
    import recorded_table
    scalac = ("-- [E007] Type Mismatch Error: /w/P.scala:2:6 ----------\n2 |@Mark(\"bad\") class NeverUsed\n"
              "  |      ^^^^^\n  |      Found:    (\"bad\" : String)\n  |      Required: Int\n"
              "  |\n  | longer explanation available when compiling with `-explain`\n1 error found\n")
    st, d = scalac_record(scalac, 1)
    assert st == "refused" and d == [["error", "P.scala", 2, 7, ["Found:    (\"bad\" : String)", "Required: Int"]]], (st, d)
    teq_rows = [json.dumps({"severity": "error", "file": "/w/P.scala", "line": 2, "col": 7, "message": "Found:    (\"bad\" : String)\nRequired: Int"})]
    assert teq_record("P.scala:2:7: error: Found...\n1 error found\n", 1, teq_rows) == ("refused", d)
    # (2) The identity and payload of a diagnostic: another message, file or column at the same line differs.
    for field, value in ((4, ["pattern match may not be exhaustive"]), (1, "Q.scala"), (3, 9)):
        other = [list(x) for x in d]
        other[0][field] = value
        assert ("refused", json.dumps(other)) != ("refused", json.dumps(d)), field
    # (3) Abnormal runs: an exit status other than 0 and 1, a panic, an empty refusal, a bound; never a verdict.
    assert teq_record("", 1, [])[0] == "abnormal", "a refusal with nothing read is an empty observation"
    assert teq_record("whatever", 2, [])[0] == "abnormal", "an exit status other than 0 and 1"
    assert teq_record("thread 'main' panicked at src/x.rs", 1, teq_rows)[0] == "abnormal"
    assert teq_record("", None, [])[0] == "abnormal", "a bound reached"
    assert scalac_record("", 1)[0] == "abnormal"
    assert teq_record("", 0, []) == ("ok", [])
    # The table's own records, read through the checks every --check makes first.
    expected = recorded_table.load(HERE / "expected.tsv", 2, ORACLE_HEADER)
    pending = recorded_table.load(HERE / "pending.txt", 3)
    validate_pending(expected, pending)
    # (3) A pending row holding an abnormal run is refused when read.
    some = next(iter(pending))
    try:
        validate_pending(expected, {**pending, some: (pending[some][0], "abnormal", "{}")})
        raise AssertionError("an abnormal pending row passed")
    except ValueError:
        pass
    # (4) A wrong expected row for this compiler is refused before any leg is judged.
    teq_key = next(k for k in expected if k[1].startswith("teq-") and k[0] != CODES_CELL)
    try:
        validate_pending({**expected, teq_key: ("ok", "[]") if expected[teq_key][0] != "ok" else ("refused", "[]")}, pending)
        raise AssertionError("a wrong teq expected row passed")
    except ValueError:
        pass
    # (5) No legs at all is refused.
    try:
        validate_pending({}, {})
        raise AssertionError("an empty leg set passed")
    except ValueError:
        pass
    # The control over the table's OWN records: each listed leg taken out of the list is an unlisted difference.
    actual = {key: expected[key] for key in expected}
    actual.update({key: row[1:] for key, row in pending.items()})
    assert recorded_table.differences(expected, pending, actual)[0] == [], "the records as they stand differ"
    for key in pending:
        rest = {k: v for k, v in pending.items() if k != key}
        assert recorded_table.differences(expected, rest, actual)[0] == [(key, "unlisted difference")], key
    by_name = {c.name: c for c in cases()}
    assert all(c.source().exists() for c in by_name.values()), "a case without its program"
    assert len(by_name) == len(list((HERE / "cases").glob("*.scala"))), "a program without its case row"
    print(f"resolved-annotations selftest: records read as planted (message, file and column count); abnormal runs and "
          f"rows refused; a wrong teq row and an empty leg set refused; {len(by_name)} cases with their programs; each "
          f"of the {len(pending)} listed legs taken out of the list is an unlisted difference")
