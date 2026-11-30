"""Exercise the suite entry points with altered records and compiler processes."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from unittest.mock import patch

import pending

from corpus import EXPECTED, HERE, OUT, ROOT, encode

RECORDS = ("missing", "malformed", "duplicate", "unknown", "timeout-record", "process-record",
           "wrong-value", "wrong-transcript", "oracle-identity", "omitted-execution", "listed-digest")


RAN = {"record": 0, "process": 0, "green": 0}


def rejected(command, reason, env=None, only_new=False):
    start = time.monotonic()
    p = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, timeout=350)
    if p.returncode != 1 or reason not in p.stdout or (only_new and "1 fail and are not in" not in p.stdout):
        raise ValueError(f"plant expected exit 1 and {reason!r}, got {p.returncode}: {p.stdout}")
    RAN["process"] += 1
    print(f"rejected ({time.monotonic()-start:.1f}s): {reason}", flush=True)


def record_plant(name, work):
    rows = EXPECTED.read_text().splitlines()
    case = "visible" if name == "listed-digest" else "literal-control"
    indices = [i for i, row in enumerate(rows) if row.startswith(case + "\t")]
    i = indices[0]
    cell = case + "/js-lean"
    if name == "missing":
        rows.pop(i)
        reason = "missing record " + cell
    elif name == "malformed":
        rows[i] = case
        reason = f"malformed record on line {i+1}"
    elif name == "unknown":
        rows[i] = "absent-" + rows[i]
        reason = "unknown cell absent-" + cell
    elif name == "duplicate":
        rows.append(rows[i])
        reason = "duplicated record " + cell
    elif name in ("wrong-value", "listed-digest"):
        for i in indices:
            a, leg, raw = rows[i].split("\t")
            r = json.loads(raw)
            if "stdout" in r:
                r["stdout"] += "changed\n"
                r["values"].append("changed")
                rows[i] = "\t".join((a, leg, encode(r)))
        reason = ("visible/js-library\twrong refusal:" if name == "listed-digest" else cell + "\twrong value:")
    else:
        a, leg, raw = rows[i].split("\t")
        r = json.loads(raw)
        if name in ("timeout-record", "process-record"):
            r["compile"] = "timeout" if name == "timeout-record" else "process failed"
            reason = f"failed compile record {cell}: " + r["compile"]
        elif name == "wrong-transcript":
            r["stdout"] += "different\n"
            reason = "wrong transcript " + cell
        elif name == "oracle-identity":
            r["target_library"] = "another library"
            reason = "wrong oracle identity " + cell
        elif name == "omitted-execution":
            del r["execution"]
            reason = "omitted execution " + cell
        rows[i] = "\t".join((a, leg, encode(r)))
    path = work / "expected.tsv"
    path.write_text("\n".join(rows) + "\n")
    return path, reason


# The compiler plants' cases: a passing one, a listed one, and the two the review's programs plant on.
SMALL = ("literal-control", "never-object-print", "cycle-library", "concurrent", "exported-val")
# A node that changes only what the engine owns (its own frames' line numbers, one frame fewer, its version line):
# the observation must not move (PLANT=engine, green). One that changes the program's own error message: it must
# (PLANT=program, red).
ENGINE_NODE = r"""#!/usr/bin/env python3
import os, re, subprocess, sys
p = subprocess.run([os.environ["REAL_NODE"], *sys.argv[1:]], capture_output=True, text=True)
sys.stdout.write(p.stdout)
err = p.stderr
if os.environ["PLANT"] == "engine":
    err = re.sub(r"(\(node:[^)]*?):\d+:\d+\)", r"\1:1:1)", err)
    err = re.sub(r"\n    at [^\n]*\(node:[^\n]*\)(?=\n\nNode)", "", err, count=1)
    err = re.sub(r"Node\.js v[\d.]+", "Node.js v22.0.0", err)
elif os.environ["PLANT"] == "program":
    err = err.replace("Cannot set property x of", "Cannot set property y of")
sys.stderr.write(err)
sys.exit(p.returncode)
"""
# The review's wrapper (owner-shared/reviews/code-rules-library-vals-tests.md), whole: a run-time effect and stderr
# added before the same overflow (PLANT=runtime), or a second error after the same refusal (PLANT=diagnostic).
REVIEW_WRAPPER = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
p = subprocess.run([os.environ["REAL_TEQ"], *args], timeout=60)
if os.environ["PLANT"] == "runtime" and p.returncode == 0 and "--std=lean" in args and "-o" in args:
    dest = Path(args[args.index("-o") + 1])
    dest.write_text('process.stdout.write("planted effect\\n"); process.stderr.write("planted stderr\\n");\n' + dest.read_text())
if os.environ["PLANT"] == "diagnostic" and p.returncode == 1 and "--std=scala-library" in args:
    dest = Path(args[args.index("--diagnostics") + 1])
    with dest.open("a") as f:
        print(json.dumps({"severity":"error", "message":"planted second error"}), file=f)
    print("error: planted second error", file=sys.stderr)
sys.exit(p.returncode)
"""


def small_suite(work):
    suite = work / "tests/library-vals"
    suite.mkdir(parents=True)
    for p in HERE.glob("*.py"):
        shutil.copy2(p, suite / p.name)
    shutil.copy2(HERE / "run.sh", suite)
    shutil.copy2(HERE / "Link.scala", suite)
    for directory in ("clients", "libraries"):
        (suite / directory).symlink_to(HERE / directory)
    (work / "tests/scala3-typing").symlink_to(ROOT / "tests/scala3-typing")
    for directory in ("board/suites", "pending", "support"):
        (work / "tests" / directory).mkdir(parents=True)
    for p in ("support/pending.py", "support/jars.sh", "board/dotty.py", "board/rows.py"):
        shutil.copy2(ROOT / "tests" / p, work / "tests" / p)
    for p in (HERE / "cases.tsv", EXPECTED, ROOT / "tests/pending/library-vals.txt",
              ROOT / "tests/board/suites/library-vals.tsv"):
        lines = [s for s in p.read_text().splitlines() if s.startswith("#") or
                 s.split("\t")[0].split("/")[0] in SMALL]
        (work / p.relative_to(ROOT)).write_text("\n".join(lines) + "\n")
    return suite


CONTROL = "9 pass, 9 fail as"


def compiler_plants(work):
    suite = small_suite(work)
    binary = Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve()
    env = dict(os.environ, TEQ=str(HERE / "plant-teq.sh"), REAL_TEQ=str(binary))
    cmd = [suite / "run.sh"]
    control = subprocess.run(cmd, env=dict(os.environ, TEQ=str(binary)), capture_output=True, text=True, timeout=90)
    if control.returncode or CONTROL not in control.stdout:
        raise ValueError("compiler plant control failed: " + control.stdout + control.stderr)
    for option, leg in (("--std=lean", "js-lean"), ("--std=scala-library", "js-library"),
                        ("interp", "interp"), ("--target jvm", "jvm")):
        print(f"option {option}", flush=True)
        rejected(cmd, f"literal-control/{leg}\tpanic", dict(env, PLANT_CASE="literal-control", PLANT_OPTION=option,
                                                            PLANT_MODE="panic"), only_new=True)
    for mode, verdict in (("panic", "panic"), ("signal", "signal SIGTERM"), ("timeout", "timeout"),
                          ("error-zero", "error diagnostic with exit 0"),
                          ("silent-one", "compiler exit 1 without error diagnostic")):
        print(f"listed {mode}", flush=True)
        rejected(cmd, "never-object-print/js-lean\t" + verdict,
                 dict(env, PLANT_CASE="never-object-print", PLANT_OPTION="--std=lean", PLANT_MODE=mode,
                      LIBRARY_VALS_SECONDS="2" if mode == "timeout" else "45"))
    wrapper = work / "teq-wrapper.py"
    wrapper.write_text(REVIEW_WRAPPER)
    wrapper.chmod(0o755)
    for plant, cell in (("runtime", "cycle-library/js-lean"), ("diagnostic", "concurrent/js-library")):
        print(f"review's {plant} program", flush=True)
        rejected(cmd, cell + "\t", dict(os.environ, TEQ=str(wrapper), REAL_TEQ=str(binary), PLANT=plant))
    fakes = work / "engine-node"
    fakes.mkdir()
    (fakes / "node").write_text(ENGINE_NODE)
    (fakes / "node").chmod(0o755)
    node_env = dict(os.environ, TEQ=str(binary), REAL_NODE=shutil.which("node"),
                    PATH=f"{fakes}:{os.environ['PATH']}")
    print("engine frames only (green)", flush=True)
    green = subprocess.run(cmd, env=dict(node_env, PLANT="engine"), capture_output=True, text=True, timeout=350)
    if green.returncode or CONTROL not in green.stdout:
        raise ValueError("a change of the engine's own frames moved the observation: " + green.stdout + green.stderr)
    RAN["green"] += 1
    print(f"kept: {CONTROL}", flush=True)
    print("the program's own error (red)", flush=True)
    rejected(cmd, "exported-val/js-lean\t", dict(node_env, PLANT="program"))
    print("missing binary", flush=True)
    rejected(cmd, "never-object-print/js-lean\tmissing binary", dict(env, TEQ=str(work / "absent")))
    original = (suite / "expected.tsv").read_bytes()
    for code in (0, 1):
        fake = work / "scala-cli"
        fake.write_text("#!/bin/sh\n" + ('echo "-- Error: Example.scala:1:1" >&2\n' if code == 0 else "") +
                        f"exit {code}\n")
        fake.chmod(0o755)
        print(f"scalac exit {code}", flush=True)
        reason = "scalac error diagnostic with exit 0" if code == 0 else "scalac exit 1 without an error diagnostic"
        rejected([*cmd, "--capture"], reason, dict(os.environ, PATH=f"{work}:{os.environ['PATH']}"))
        if (suite / "expected.tsv").read_bytes() != original:
            raise ValueError("failed capture published records")
    (suite / "cases.tsv").write_text("")
    print("empty inventory", flush=True)
    rejected(cmd, "empty cell set", env)


def verdict(judge, path):
    output = io.StringIO()
    with redirect_stdout(output):
        try:
            status = judge(path)
        except ValueError as e:
            print(f"library-vals: invalid run: {e}")
            status = 1
    return status, output.getvalue()


def record_plants(names, work, cases, collect, reuse_clean):
    judge = collect(cases, work)
    shutil.copy2(pending.path("library-vals"), work / "library-vals.txt")
    with patch.object(pending, "DIR", work):
        clean = verdict(judge, EXPECTED)
        if clean[0]:
            raise ValueError("record plant control failed: " + clean[1])
        print(clean[1], end="", flush=True)
        missed = []
        for name in names:
            start = time.monotonic()
            path, reason = record_plant(name, work)
            status, output = clean if reuse_clean else verdict(judge, path)
            if status == 0:
                print(f"plant {name} ({time.monotonic()-start:.3f}s): accepted", flush=True)
                missed.append(name)
                continue
            refusal = next((line.strip() for line in output.splitlines() if reason in line), None)
            if status != 1 or not refusal:
                raise ValueError(f"{name}: expected exit 1 and {reason!r}, got {status}: {output}")
            RAN["record"] += 1
            print(f"plant {name} ({time.monotonic()-start:.3f}s): {refusal}", flush=True)
        if missed:
            raise ValueError("judge accepted plants: " + ", ".join(missed))


def self_test(selected, cases, collect):
    groups = (*RECORDS, "compiler")
    names = {"all": groups, "reuse-clean-verdict": RECORDS}.get(selected, (selected,))
    if any(name not in groups for name in names):
        raise ValueError(f"unknown plant {selected}")
    records = [name for name in names if name in RECORDS]
    if records:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            record_plants(records, Path(tmp), cases, collect, selected == "reuse-clean-verdict")
    if "compiler" in names:
        print("plant compiler", flush=True)
        start = time.monotonic()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            compiler_plants(Path(tmp))
        print(f"plant compiler ({time.monotonic()-start:.3f}s)", flush=True)
    # How many of each kind ran: a kind that ran none cannot read as passed.
    print("library-vals self-test: rejected " + ", ".join(names) +
          f"; ran {RAN['record']} record plants against one collection, {RAN['process']} compiler and recorder "
          f"plants through their wrappers, {RAN['green']} green plants")
