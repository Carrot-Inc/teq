"""Run compiler and recorder plants on a private slice of the member corpus."""
import json
import os
from pathlib import Path
import shutil
import subprocess

from corpus import EXPECTED, HERE, ROOT


def compiler_plants(work):
    passing, listed = "outer_override_run_1", "extra_using_abstract"
    tests = work / "tests"
    suite = tests / "members"
    for case in (passing, listed):
        shutil.copytree(HERE / "cases" / case, suite / "cases" / case)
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
                 s.split("\t", 1)[0].split("/")[0] in (passing, listed)]
        (work / path.relative_to(ROOT)).write_text("\n".join(lines) + "\n")

    real = Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve()
    outcomes = []

    def run(name, reason, *args, code=1, **env):
        proc = subprocess.run([suite / "run.sh", *args], cwd=work, text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=100,
                              env={**os.environ, "TEQ": str(real), "REAL_TEQ": str(real), **env})
        ok = proc.returncode == code and reason in proc.stdout
        outcomes.append(ok)
        print(f"{name}: {'ok' if ok else 'FAILED'} (exit {proc.returncode}, expected {reason!r})", flush=True)
        if not ok:
            print(proc.stdout.rstrip())

    run("control", "5 pass, 5 fail as", code=0)

    def plant(case, leg, option, mode, reason, **env):
        run(f"{case}/{leg} {mode} {option}", reason, TEQ=str(HERE / "plant-teq.sh"), PLANT_CASE=case,
            PLANT_MODE=mode, PLANT_OPTION=option, **env)

    for mode, reason in (("panic", "panic"), ("signal", "signal SIGSEGV"), ("timeout", "timed out")):
        plant(listed, "check", "compiler check", mode, f"{listed}/check\t{reason}",
              **({"MEMBERS_CELL_SECONDS": "2"} if mode == "timeout" else {}))
    run("missing binary", "missing executable", TEQ=str(work / "missing-teq"))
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

    lines = records.read_text().splitlines()
    for i, line in enumerate(lines):
        f = line.split("\t")
        if f[:2] == [listed, "check"]:
            diagnostics = json.loads(f[3])
            diagnostics[0][4].append("changed oracle message")
            f[3] = json.dumps(diagnostics)
            lines[i] = "\t".join(f)
    changed = work / "changed.tsv"
    changed.write_text("\n".join(lines) + "\n")
    run("changed listed oracle", f"{listed}/check\twrong acceptance", "--records", changed)

    for leg, option in (("check", "compiler check"), ("interp", "interp"), ("js-lean", "--std=lean"),
                        ("js-library", "--std=scala-library"), ("jvm", "--target jvm")):
        plant(passing, leg, option, "panic", f"{passing}/{leg}\tpanic")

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
    return all(outcomes)
