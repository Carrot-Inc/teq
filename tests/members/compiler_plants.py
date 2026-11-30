"""Run compiler and recorder plants on a private slice of the member corpus."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from corpus import EXPECTED, HERE, ROOT


def compiler_plants(work):
    passing, listed = "outer_override_run_1", "extra_using_abstract"
    tests = work / "tests"
    suite = tests / "members"
    selected = (passing, listed, "method_info", "completion_min", "completion_warm")
    for case in selected:
        path = Path("cases" if case in (passing, listed) else "cases/adaptation") / case
        shutil.copytree(HERE / path, suite / path)
    (suite / "adaptation").symlink_to(HERE / "adaptation")
    for file in ("run.py", "run.sh", "capture.py", "corpus.py"):
        shutil.copy2(HERE / file, suite)
    for directory in ("support", "scala3-typing"):
        (tests / directory).symlink_to(ROOT / "tests" / directory)
    (tests / "board/suites").mkdir(parents=True)
    for file in ("dotty.py", "rows.py"):
        (tests / "board" / file).symlink_to(ROOT / "tests/board" / file)
    (tests / "pending").mkdir()
    for path in (EXPECTED, ROOT / "tests/pending/members.txt", ROOT / "tests/board/suites/members.tsv"):
        lines = [s for s in path.read_text().splitlines() if s.startswith("#") or
                 s.split("\t", 1)[0].split("/")[0] in selected]
        (work / path.relative_to(ROOT)).write_text("\n".join(lines) + "\n")

    real = Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve()
    outcomes = []

    def run(name, reason, *args, code=1, **env):
        start = time.monotonic()
        proc = subprocess.run([suite / "run.sh", *args], cwd=work, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=100,
                              env={**os.environ, "TEQ": str(real), "REAL_TEQ": str(real), **env})
        ok = proc.returncode == code and reason in proc.stdout
        outcomes.append(ok)
        print(f"{name}: {'ok' if ok else 'FAILED'} (exit {proc.returncode}, expected {reason!r}, {time.monotonic()-start:.1f}s)", flush=True)
        if not ok:
            print(proc.stdout.rstrip())

    run("control", "6 pass, 7 fail as", code=0)

    def plant(case, leg, option, mode, reason, **env):
        run(f"{case}/{leg} {mode} {option}", reason, TEQ=str(HERE / "plant-teq.sh"), PLANT_CASE=case,
            PLANT_MODE=mode, PLANT_OPTION=option, **env)

    for mode, reason in (("panic", "panic"), ("signal", "signal SIGSEGV"), ("timeout", "timed out")):
        plant(listed, "check", "compiler check", mode, f"{listed}/check\t{reason}",
              **({"MEMBERS_CELL_SECONDS": "2"} if mode == "timeout" else {}))
    run("missing binary", f"{listed}/check\tmissing executable", TEQ=str(work / "missing-teq"))
    for case in (passing, listed):
        for mode, reason in (("error-zero", "inconsistent diagnostic exit 0"),
                             ("silent-one", "compiler exited 1 without a diagnostic")):
            plant(case, "check", "compiler check", mode, reason)

    records = suite / "expected.tsv"
    # The review's two programs (owner-shared/reviews/code-rules-members-suite.md): a record rewritten to `no oracle`
    # over a compiler that panics on that cell, and the oracle's header naming another compiler.
    rows = records.read_text().splitlines()
    for mode, planted, reason in (
            ("no-oracle", [f"{passing}\tinterp\tno oracle\t[]\t\"planted loss of oracle\""
                           if r.startswith(f"{passing}\tinterp\t") else r for r in rows],
             f"no oracle in record {passing}/interp"),
            ("header", [rows[0].replace("scalac 3.8.4", "scalac 2.13.16"), *rows[1:]],
             "malformed record header on line 1")):
        record = work / f"reproduce-{mode}.tsv"
        record.write_text("\n".join(planted) + "\n")
        run(f"review's {mode} program", reason, "--records", record,
            **({"TEQ": str(HERE / "plant-teq.sh"), "PLANT_CASE": passing, "PLANT_MODE": "panic",
                "PLANT_OPTION": "interp"} if mode == "no-oracle" else {}))

    # A planted oracle judged against a collection that no run kept fails by name.
    oracle = work / "observation-oracle.tsv"
    oracle.write_bytes(records.read_bytes())
    run("observation never kept", "no kept observation at", "--records", oracle, "--observation",
        work / "never-kept.json")

    for bound_case, kind in ((listed, "wrong acceptance"), ("method_info", "wrong refusal")):
        lines = records.read_text().splitlines()
        for i, line in enumerate(lines):
            f = line.split("\t")
            if f[:2] == [bound_case, "check"]:
                diagnostics = json.loads(f[3])
                diagnostics[0][4].append("changed oracle message")
                f[3] = json.dumps(diagnostics)
                lines[i] = "\t".join(f)
        changed = work / "changed.tsv"
        changed.write_text("\n".join(lines) + "\n")
        run("changed listed oracle", f"{bound_case}/check\t{kind}", "--records", changed)

    for leg, option in (("check", "compiler check"), ("interp", "interp"), ("js-lean", "--std=lean"),
                        ("js-library", "--std=scala-library"), ("jvm", "--target jvm")):
        plant(passing, leg, option, "panic", f"{passing}/{leg}\tpanic")

    # The adaptation review's wrapper (owner-shared/reviews/code-rules-adaptation-tests.md): every warm trial at eight
    # threads refused with a diagnostic, an ordinary status the controls once counted without its oracle.
    refusing = work / "refusing-teq"
    refusing.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
a = sys.argv[1:]
if any('/completion_warm/' in s for s in a) and '--threads' in a and a[a.index('--threads')+1] == '8':
    Path(a[a.index('--diagnostics')+1]).write_text(json.dumps({'severity':'error','file':'Main.scala','line':2,'col':1,'message':'planted warm-control refusal'})+'\\n')
    sys.exit(1)
os.execv(os.environ['REAL_TEQ'], [os.environ['REAL_TEQ'], *a])
""")
    refusing.chmod(0o755)
    run("warm control refused at eight threads", "completion_warm --threads 8: wrong refusal", TEQ=str(refusing))

    plant("completion_min", "check", "--threads 1", "panic", "completion_min/check\tpanic")
    plant("completion_warm", "check", "--threads 1", "panic", "completion_warm/check\tpanic")
    for case in ("completion_min", "completion_warm"):
        plant(case, "worker", "--threads 8", "panic", f"{case} --threads 8: panic")

    fake = work / "scala-cli"
    original = records.read_bytes()
    for code in (0, 1):
        fake.write_text("""#!/bin/sh
mkdir -p classes
echo planted > classes/Main.class
echo "$PWD/classes"
""" + ("""cat >&2 <<'BOX'
-- Error: Main.scala:1:1 ----
1 |x
  |^
  |planted
1 error found
Compilation failed
BOX
""" if code == 0 else "") + f"exit {code}\n")
        fake.chmod(0o755)
        run(f"scalac exit {code}", f"recorder failed: scalac exited {code}:", "--capture",
            PATH=f"{work}:{os.environ['PATH']}")
        if records.read_bytes() != original:
            print("FAILED: recorder published a changed oracle")
            outcomes.append(False)
    return outcomes
