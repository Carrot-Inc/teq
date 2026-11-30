"""Exercise the normal runner with one edit to a private copy of the oracle."""
import json
import subprocess
import tempfile
import time
from pathlib import Path

from corpus import EXPECTED, HERE, ROOT
import pending
from compiler_plants import compiler_plants


def self_test():
    original = EXPECTED.read_text().splitlines()
    cells = {i: line.split("\t") for i, line in enumerate(original) if not line.startswith("#")}
    listed = pending.read("members")
    passing = [(i, fields) for i, fields in cells.items() if "/".join(fields[:2]) not in listed]
    value = next(i for i, f in passing if f[1] != "check" and f[2] == "accept" and json.loads(f[4]))
    refusal = next(i for i, f in passing if f[1] == "check" and f[2] == "refuse")
    plants = [("missing", value, "missing record"), ("malformed", value, "malformed record"),
              ("duplicate", value, "duplicated record"), ("unknown", value, "unknown cell"),
              ("harness timeout", value, "harness timeout in record"),
              ("process failed", value, "process failed in record"),
              ("no oracle", value, "no oracle in record"),
              ("wrong version header", value, "malformed record header on line 1"),
              ("missing header", value, "malformed record header on line 1"),
              ("wrong value", value, "wrong value:"), ("changed refusal", refusal, "wrong refusal: check: diagnostic")]
    outcomes = []
    with tempfile.TemporaryDirectory(dir=ROOT / "out/members") as tmp:
        compilers_ok = compiler_plants(Path(tmp))
        # One collection: the whole suite runs once, and every planted oracle is judged against what it observed.
        observation = Path(tmp) / "observation.json"
        start = time.monotonic()
        control = subprocess.run([HERE / "run.sh", "--keep-observation", observation], text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=360)
        control_ok = control.returncode == 0 and observation.is_file()
        print(f"control: {'passed' if control_ok else 'FAILED'} (exit {control.returncode}; "
              f"{time.monotonic()-start:.1f}s)", flush=True)
        if not control_ok:
            print(control.stdout)
        for name, i, reason in plants:
            lines = original.copy()
            fields = cells[i].copy()
            if name == "missing":
                lines.pop(i)
            elif name == "duplicate":
                lines.append(lines[i])
            elif name == "malformed":
                lines[i] = fields[0]
            elif name == "wrong version header":
                lines[0] = lines[0].replace("scalac 3.8.4", "scalac 2.13.16")
            elif name == "missing header":
                lines.pop(0)
            else:
                if name == "unknown":
                    fields[0] += "_unknown"
                elif name == "wrong value":
                    fields[4] = json.dumps(json.loads(fields[4]) + "different\n")
                elif name == "changed refusal":
                    diags = json.loads(fields[3])
                    next(d for d in diags if d[0] == "error")[4] = ["a different message"]
                    fields[3] = json.dumps(diags)
                else:
                    fields[2] = name
                lines[i] = "\t".join(fields)
            path = Path(tmp) / "expected.tsv"
            path.write_text("\n".join(lines) + "\n")
            start = time.monotonic()
            run = subprocess.run([HERE / "run.sh", "--records", path, "--observation", observation], text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=360)
            message = run.stdout
            cell = "/".join(fields[:2])
            if name == "malformed":
                reason = f"malformed record on line {i + 1}"
            elif name == "wrong value":
                reason = (f"{cell}\twrong value: expected {json.loads(fields[4])!r}, "
                          f"got {json.loads(cells[i][4])!r}")
            elif name == "changed refusal":
                reason = f"{cell}\t{reason}"
            elif name in ("wrong version header", "missing header"):
                pass
            else:
                reason += " " + cell
            ok = run.returncode == 1 and reason in message
            if name == "changed refusal":
                ok = ok and "a different message" in message
            outcomes.append(ok)
            verdict = "rejected" if ok else "FAILED"
            print(f"{name}: {verdict} ({reason.strip()}; {time.monotonic()-start:.1f}s)", flush=True)
            if not ok:
                print(message)
    print("members self-test: " + ", ".join(f"{p[0]} {'rejected' if ok else 'FAILED'}"
                                             for p, ok in zip(plants, outcomes)) +
          f", control {'passed' if control_ok else 'FAILED'}"
          f", compiler and recorder plants {'passed' if compilers_ok else 'FAILED'}")
    return int(not (control_ok and compilers_ok and all(outcomes)))
