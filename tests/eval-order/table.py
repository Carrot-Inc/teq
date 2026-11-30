"""Run each evaluation-order cell in a fresh process and compare its complete record."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from zipfile import is_zipfile

import gen

ROOT = Path("tests/eval-order")
OUT = Path("out/eval-order")
RECORDS = ROOT / "records"
BOUND = 60
ORACLE = {"js": "scalajs", "js-std": "scalajs", "interp": "scalac-jvm", "jvm": "scalac-jvm"}
VERSION = {"scalac-jvm": "3.8.4", "scalajs": "1.22.0"}
JS_STD_MARKER = b"class scala$collection$immutable$ArraySeq$ofInt extends "
LIB = OUT / "scala-library-3.8.4.jar"
sys.path[:0] = ["tests/board", "tests/support"]
import dotty
import pending


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, record):
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def inventory():
    expected = {name: (family, rung, digest(source.encode())) for name, family, rung, source in gen.sources()}
    cells = {}
    for row in (ROOT / "manifest.tsv").read_text().splitlines():
        name, family, rung, sha = row.split("\t")
        require(name not in cells and expected.get(name) == (family, rung, sha), f"bad manifest row: {name}")
        directory = ROOT / "cells" / name
        require(directory.is_dir(), f"missing cell directory: {name}")
        require({p.name for p in directory.iterdir()} == {"Main.scala"}, f"unexpected cell contents: {name}")
        require(digest((directory / "Main.scala").read_bytes()) == sha, f"changed source: {name}")
        cells[name] = sha
    for name in set(expected) | {p.name for p in (ROOT / "cells").iterdir()}:
        require(name in cells, f"cell absent from manifest: {name}")
    return cells


def process(cmd, limit=BOUND):
    cmd = list(map(str, cmd))
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as child:
        try:
            out, err = child.communicate(timeout=limit)
            code = child.returncode
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            out, err = child.communicate()
            code = None
    return {"command": cmd, "exit": code if code is not None and code >= 0 else None,
            "signal": -code if code is not None and code < 0 else None, "timed_out": code is None,
            "stdout": out.decode(errors="replace").splitlines(), "stderr": err.decode(errors="replace").splitlines()}


def js_counts(file):
    data = file.read_bytes()
    return len(data), data.count(b"let ")


def strings(seq):
    return isinstance(seq, list) and all(isinstance(s, str) for s in seq)


def validate(r, cells, leg):
    name = r["cell"]
    require(name in cells, f"unknown cell: {name}")
    require(r["leg"] == leg and r["source_sha256"] == cells[name], f"wrong leg or source: {name}")
    require(r.get("version") == VERSION[leg], f"{name}: wrong oracle version for {leg}")
    c = r["compile"]
    for p in [c] + ([r["run"]] if "run" in r else []):
        require(strings(p["command"]) and p["command"] and type(p["exit"]) is int and
                p["signal"] is None and p["timed_out"] is False, f"{name}: failed oracle process")
    if leg == "scalac-jvm" or c.get("diagnostics_from") == "scalac-jvm":
        require(strings(c["options"]) and c["options"], f"{name}: missing scalac options")
    require(c["missing_artifact"] is False and c["exit"] in (0, 1), f"{name}: failed oracle compile")
    require(isinstance(c["diagnostics"], list), f"{name}: malformed diagnostics")
    for d in c["diagnostics"]:
        require(d["severity"] in {"error", "warning", "migration warning", "info"} and strings(d["message"])
                and (any(d["message"]) or (d.get("reader") and d.get("rendered")))
                and (d["file"] is None or isinstance(d["file"], str))
                and all(d[k] is None or type(d[k]) is int for k in ("line", "column")), f"{name}: malformed diagnostic")
    refused = any(d["severity"] == "error" for d in c["diagnostics"])
    require(refused == (c["exit"] == 1) and ("run" in r) != refused, f"{name}: inconsistent refusal")
    if leg == "scalajs":
        require((c.get("diagnostics_from") == "scalac-jvm") == refused, f"{name}: diagnostic origin")
    # The linked bundle's size belongs to every cell at once: a cell's record holds only its own observations.
    require("js" not in r, f"{name}: an oracle record holds no JavaScript metrics")
    if not refused:
        run = r["run"]
        require(strings(run["stdout"]) and strings(run["stderr"]) and run["exit"] == 0 and run["stdout"] and
                run["stdout"][-1].startswith("counts: ") and "; state: " in run["stdout"][-1],
                f"{name}: failed oracle run: {run}")


def load_records(cells, leg, directory=RECORDS):
    records = {}
    for path in sorted(directory.iterdir()):
        require(path.is_file() and any(path.name.endswith(f".{kind}.json") for kind in ORACLE.values()),
                f"unknown oracle record: {path}")
        if not path.name.endswith(f".{leg}.json"):
            continue
        try:
            data = path.read_bytes()
            r = json.loads(data)
            validate(r, cells, leg)
            name = r["cell"]
            require(name not in records, f"duplicate record: {name}")
            require(path.name == f"{name}.{leg}.json", f"misnamed or duplicate record: {name}")
            records[name] = r, digest(data)
        except (KeyError, TypeError, ValueError) as ex:
            raise ValueError(f"{path}: {ex}") from ex
    for name in cells:
        require(name in records, f"missing {leg} record for {name}")
    return records


def compile_cell(teq, name, leg, work, limit=BOUND):
    directory = work / f"{name}@{leg}"
    directory.mkdir(parents=True, exist_ok=True)
    diag = directory / "diagnostics.jsonl"
    diag.unlink(missing_ok=True)
    source = ROOT / "cells" / name
    file = directory / ("cell.jar" if leg == "jvm" else "cell.js")
    file.unlink(missing_ok=True)
    if leg == "interp":
        cmd = [teq, "interp", source]
    else:
        cmd = [teq, "compiler", "build", source, "-o", file]
        if leg == "js-std":
            cmd += ["--std=scala-library"]
        if leg == "jvm":
            cmd += ["--target", "jvm", "--classpath", LIB]
    compiled = process(cmd + ["--diagnostics", diag], limit)
    raw = [json.loads(line) for line in diag.read_text().splitlines()] if diag.exists() else []
    compiled["diagnostics"] = raw
    compiled["missing_artifact"] = (compiled["exit"] == 0 and leg != "interp"
                                    and not (file.is_file() and (leg != "jvm" or is_zipfile(file))))
    return compiled, file


def capture(teq, name, leg, source_sha, oracle_sha, work=OUT, limit=BOUND):
    compiled, file = compile_cell(teq, name, leg, work, limit)
    raw = compiled["diagnostics"]
    r = dict(cell=name, leg=leg, source_sha256=source_sha, oracle_sha256=oracle_sha, compile=compiled)
    if leg == "interp" and (compiled["stdout"] or compiled["exit"] == 0 or
                            (compiled["exit"] == 3 and not any(d["severity"] == "error" for d in raw))):
        r["run"] = {k: compiled[k] for k in ("command", "exit", "signal", "timed_out", "stdout", "stderr")}
        # interp prints the typer's report before the program starts, on the same descriptor.
        stderr = r["run"]["stderr"]
        for d in raw:
            shown = d.get("shown", "").splitlines()
            if stderr[:len(shown)] == shown:
                stderr = stderr[len(shown):]
        r["run"]["stderr"] = stderr
        compiled.update(exit=0, signal=None, timed_out=False, stdout=[], stderr=[])
    if leg in ("js", "js-std") and file.is_file():
        r["std"] = "scala-library" if JS_STD_MARKER in file.read_bytes() else "lean"
    if leg != "interp" and compiled["exit"] == 0 and not compiled["missing_artifact"]:
        if leg == "jvm":
            r["run"] = process(["java", "-cp", f"{file}:{LIB}", "TeqMain"], limit)
        else:
            r["run"] = process(["node", file], limit)
    save(file.parent / "record.json", r)
    return r


def observation(record):
    def status(p):
        return dict(exit=p["exit"], signal=p["signal"], timed_out=p["timed_out"],
                    panic=p["exit"] == 101 or any("panicked at" in line for line in p["stderr"]))

    c = record["compile"]
    diagnostics = [dict(severity=d["severity"], file=Path(d["file"]).name if d.get("file") else None,
                        line=d.get("line"), column=d.get("col"), message=d["message"].splitlines())
                   for d in c["diagnostics"] if d["severity"] in ("error", "warning", "migration warning")]
    obs = {"compile": dict(status(c), missing_artifact=c["missing_artifact"], diagnostics=diagnostics)}
    if "run" in record:
        run = record["run"]
        obs["run"] = dict(status(run), stdout=run["stdout"], stderr=run["stderr"])
    if "std" in record:
        obs["std"] = record["std"]
    return obs


def abnormal(p):
    if p["timed_out"]:
        return "timed out"
    if p["signal"]:
        return f"signal {p['signal']}"
    if p["panic"]:
        return "panic"
    return None


def compile_problem(c):
    has_error = any(d["severity"] == "error" for d in c["diagnostics"])
    if c["exit"] == 0 and has_error:
        return "compile: exit 0 with an error"
    if c["exit"] == 1 and not has_error:
        return "compile: exit 1 without an error"
    if c["missing_artifact"]:
        return "refused: missing artifact"
    return None


def difference(actual, oracle, leg):
    c = actual["compile"]
    want = oracle["compile"]
    problem = abnormal(c) or (abnormal(actual["run"]) if "run" in actual else None)
    problem = problem or compile_problem(c)
    if problem:
        return problem
    if actual.get("std") == "lean" and leg == "js-std":
        return "std: lean under --std=scala-library"
    if actual.get("std") == "scala-library" and leg == "js":
        return "std: scala-library without the option"
    if c["exit"] and not want["exit"]:
        first = next((d for d in c["diagnostics"] if d["severity"] == "error"), None)
        reason = first["message"][0] if first and first["message"] else f"exit {c['exit']}"
        return f"refused: {reason}"
    if not c["exit"] and want["exit"]:
        code = actual["run"]["exit"]
        return "accepted" if code == 0 else f"accepted, run exit {code}"
    if want["exit"]:
        if c["exit"] != 1:
            return f"exit: expected refusal (1), got {c['exit']}"
        raw = [dict(d, col=d["column"], message="\n".join(d["message"])) for d in c["diagnostics"]]
        # held_to_oracle uses teq_sequence and scalac_sequence, both through dotty.comparable.
        verdict, note = dotty.held_to_oracle(str(Path.cwd()), want, raw)
        return None if verdict == "pass" else f"diagnostics: {note}"
    run, expected = actual["run"], oracle["run"]
    if run["exit"] != expected["exit"]:
        return f"exit: expected {expected['exit']}, got {run['exit']}"
    for key in ("stdout", "stderr"):
        a, b = run[key], expected[key]
        for i in range(max(len(a), len(b))):
            if a[i:i+1] != b[i:i+1]:
                got = repr(a[i]) if i < len(a) else "<end>"
                wanted = repr(b[i]) if i < len(b) else "<end>"
                return f"{key} line {i + 1}: expected {wanted}, got {got}"
    return None


def judge(actual, oracle):
    require(oracle["cell"] == actual["cell"] and oracle["source_sha256"] == actual["source_sha256"]
            and ORACLE[actual["leg"]] == oracle["leg"], "record paired with the wrong oracle")
    obs = observation(actual)
    diff = difference(obs, oracle, actual["leg"])
    if diff:
        data = json.dumps(obs, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        return f"{diff} [oracle {actual['oracle_sha256'][:12]}] [teq {digest(data)[:12]}]"
    return None


def bound(failures, listed):
    for name, note in failures.items():
        require(name not in listed or pending.clean(note) == listed[name],
                f"{name}: listed as '{listed.get(name)}', now '{pending.clean(note)}'")
