#!/usr/bin/env python3
"""Inject one fault at the compiler process or its emitted artifact."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def main(args):
    if "interp" in args:
        leg = "interp"
    elif "--target" in args:
        leg = "jvm"
    elif "--std=scala-library" in args:
        leg = "js-std"
    else:
        leg = "js"
    cmd = [os.environ["PLANT_TEQ"], *args]
    if leg != os.environ["PLANT_LEG"]:
        os.execv(cmd[0], cmd)
    fault = os.environ["PLANT_FAULT"]
    if fault == "timeout":
        time.sleep(5)
        return 0
    if fault == "panic":
        print("thread 'main' panicked at planted", file=sys.stderr)
        return 101
    if fault == "option-dropped":
        cmd.remove("--std=scala-library")
    if fault == "target-dropped":
        i = cmd.index("--target")
        del cmd[i:i+2]
    if fault == "counts":
        result = subprocess.run(cmd, stdout=subprocess.PIPE, check=True, timeout=60)
        assert result.stdout.count(b"counts: a=1,b=1;") == 1
        sys.stdout.buffer.write(result.stdout.replace(b"counts: a=1,b=1;", b"counts: a=0,b=1;"))
        return 0
    result = subprocess.run(cmd, timeout=60)
    if result.returncode:
        return result.returncode
    if fault == "accepted-throw":
        print("planted uncaught runtime exception", file=sys.stderr)
        return 3
    if fault == "exit1-without-error":
        return 1
    if fault == "exit0-with-error":
        diag = Path(args[args.index("--diagnostics") + 1])
        with diag.open("a") as f:
            print(json.dumps(dict(severity="error", file="Main.scala", line=41, col=1,
                                  message="planted compile error")), file=f)
        print("error: planted compile error", file=sys.stderr)
    if fault == "tail":
        file = Path(args[args.index("-o") + 1])
        data = file.read_bytes()
        assert data.count(b"this.n = 1;") == 1
        file.write_bytes(data.replace(b"this.n = 1;", b"this.n = 9;"))
    if fault == "harmless-shift":
        with Path(args[args.index("-o") + 1]).open("ab") as f:
            f.write(b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
