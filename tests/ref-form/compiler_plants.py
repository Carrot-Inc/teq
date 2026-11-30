"""Exercise collection and recording with private fixtures and executable wrappers."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def compiler_plants(work, teq, library):
    suite = Path(__file__).resolve().parent
    root = work / "tests/ref-form"
    passing, listed, qualified = "module", "call-import", "qualified-this"
    for case in (passing, listed, qualified):
        shutil.copytree(suite / "cases" / case, root / "cases" / case)
    shutil.copytree(suite / "client", root / "client")
    for file in (Path("tests/ref-form/cases.tsv"), Path("tests/pending/ref-form.txt")):
        lines = [line for line in file.read_text().splitlines()
                 if line.startswith("#") or line.split("\t")[0] in ("case", passing, listed, qualified, "client")]
        (work / file).parent.mkdir(parents=True, exist_ok=True)
        (work / file).write_text("\n".join(lines) + "\n")

    outcomes = []

    def run(name, reason, *options, code=1, binary=teq, absent="", also="", **env):
        result = subprocess.run([sys.executable, "-B", suite / "run.py", binary, library, *options],
                                env={**os.environ, "REAL_TEQ": str(teq), **env}, cwd=work,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
        ok = (result.returncode == code and reason in result.stdout and also in result.stdout and
              not (absent and absent in result.stdout))
        print(f"{name}: {'ok' if ok else 'FAILED'} (exit {result.returncode}, expected {reason!r})", flush=True)
        if not ok:
            print(result.stdout.rstrip())
        outcomes.append(ok)

    def plant(case, mode, reason, workers=1, **env):
        run(f"{case} {mode} --threads {workers}", f"FAIL ('{case}', 'arg'): {reason}", "--no-client",
            "--workers", str(workers), binary=suite / "plant-teq.sh", PLANT_CASE=case, PLANT_MODE=mode,
            PLANT_THREADS=str(workers), absent=f"{case} --threads {9-workers}:", **env)

    run("control", "0 unexpected, 0 invalid", "--no-client", code=0)
    plant(listed, "panic", "compiler panic")
    plant(listed, "signal", "compiler signal 11")
    plant(listed, "timeout", "compiler timeout", REF_FORM_CELL_SECONDS="1")
    run("missing binary", "missing teq", "--no-client", binary=work / "missing-teq", code=2)
    for case in (passing, listed):
        plant(case, "error-zero", "compiler exit 0 with an error diagnostic")
        plant(case, "silent-one", "compiler exit 1 without an error diagnostic")
    for workers in (1, 8):
        plant(passing, "panic", "compiler panic", workers)

    # The review's wrapper (owner-shared/reviews/code-rules-ref-form-suite.md): this compiler's trees of a listed
    # cell replaced by an unrelated module's, a difference of another kind than its line's.
    unrelated = work / "unrelated-teq"
    unrelated.write_text("""#!/usr/bin/env bash
if [[ "$1" == tasty && "$2" == --trees && "$3" == */qualified-this/[18]/p/C.tasty ]]; then
  exec "$REAL_TEQ" tasty --trees tests/ref-form/cases/module/C.tasty
fi
exec "$REAL_TEQ" "$@"
""")
    unrelated.chmod(0o755)
    run("listed cell, unrelated difference", f"FAIL ('{qualified}', 'arg'): listed as '3 class-qualified this written "
        "as THIS', observed '4 structural difference'", "--workers", "8", "--no-client", binary=unrelated,
        also=f"FAIL ('{qualified}', 'rhs'): listed as")

    fixture = root / "cases" / listed / "C.tasty"
    shutil.copyfile(suite / "cases/call-package/C.tasty", fixture)
    run("changed listed oracle", f"FAIL ('{listed}', 'arg'): scalac rendering changed", "--no-client")

    def fixtures():
        return {p: p.read_bytes() for p in root.rglob("*") if p.suffix in (".class", ".tasty")}

    fake = work / "scala-cli"
    for code, reason in ((0, "exit 0 with an error diagnostic"), (1, "exit 1 without an error diagnostic")):
        fake.write_text("""#!/bin/sh
while [ "$1" != -d ]; do shift; done
case "$2" in
  */client/classes) product=lib/Lib.tasty ;;
  *) product=p/C.tasty ;;
esac
mkdir -p "$2/${product%/*}"
echo planted > "$2/$product"
""" + ("""cat >&2 <<'BOX'
-- Error: C.scala:1:1 ----
1 |x
  |^
  |planted
1 error found
Compilation failed
BOX
""" if code == 0 else "") + f"exit {code}\n")
        fake.chmod(0o755)
        original = fixtures()
        run(f"scalac exit {code}", reason, "--record", code=2, PATH=f"{work}:{os.environ['PATH']}")
        if original != fixtures():
            outcomes.append(False)
            print("FAILED: recorder published changed fixtures")
    return all(outcomes)
