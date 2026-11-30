#!/usr/bin/env python3
"""Run the compiler with a planted change to one option, result or emitted call."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

wrapper = Path(sys.argv[0])
plant = wrapper.name
compiler = str(wrapper.with_name("real-compiler"))
args = sys.argv[1:]

options = {"see-library": ["--std=scala-library"], "see-jvm": ["--target", "jvm"],
           "see-interp": ["interp"], "strip-std": ["--std=scala-library"],
           "strip-target": ["--target", "jvm"], "strip-interp": ["interp"]}

if plant == "node":
    print("v24.11.1")
    sys.exit(0)
if plant == "source-substituted":
    if args[:1] == ["interp"] and any(a.endswith("/product-controls/Main.scala") for a in args):
        i = args.index("--classpath") + 1
        args[i] = os.pathsep.join(p for p in args[i].split(os.pathsep) if not Path(p).is_dir())
        args.append(str(Path(__file__).resolve().parent / "products/RootCalls.scala"))
    os.execv(compiler, [compiler, *args])
if plant == "reflective-name" and not (
        args[:2] == ["compiler", "build"] and "--target" not in args and "--std=scala-library" in args
        and any(a.endswith("/structural/Main.scala") for a in args)):
    os.execv(compiler, [compiler, *args])
if plant == "scala-cli":
    time.sleep(2)
    sys.exit(1)
if plant in options:
    option = options[plant]
    for i in range(len(args)):
        if args[i:i + len(option)] == option:
            if plant.startswith("see-"):
                sys.exit(77)
            del args[i:i + len(option)]
            break
    os.execv(compiler, [compiler, *args])
if plant in ("strip-threads", "strip-products"):
    option = "--" + plant.removeprefix("strip-")
    while option in args:
        i = args.index(option)
        del args[i:i + 2]
    os.execv(compiler, [compiler, *args])
if plant == "raise-threads":
    for i in range(len(args)):
        if args[i:i + 2] == ["--threads", "1"]:
            args[i + 1] = "8"
    os.execv(compiler, [compiler, *args])

p = subprocess.run([compiler, *args], timeout=110)
if plant == "crash":
    sys.exit(101)
if plant == "error-at-zero":
    sys.exit(0)
if plant == "no-error-at-one":
    sys.exit(1)
if plant == "value":
    print("another value")
elif plant == "stderr":
    print("extra stderr", file=sys.stderr)
elif plant == "second-error":
    path = Path(args[args.index("--diagnostics") + 1])
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    errors = [row for row in rows if row.get("severity") == "error"]
    errors[1]["message"] += " changed"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
else:
    if p.returncode:
        sys.exit(p.returncode)
    path = Path(args[args.index("-o") + 1])
    script = path.read_text()
    changes = {
        "retargeted": [("child.equals(({}))", "child.twin(({}))"),
                       ("class Parent {", 'class Parent { twin(x) { println$Any("Parent.equals"); return true; }')],
        "dropped": [("child.equals(({}))", "true")],
        "body": [('"Parent.equals"', '"different equals body"')],
        "comment-line": [],
        "reflective-name": [('applyDynamic("toString",', 'applyDynamic("hashCode",')],
    }
    for before, after in changes[plant]:
        if script.count(before) != 1:
            sys.exit(f"{plant}: expected exactly one {before}")
        script = script.replace(before, after)
    if plant == "comment-line":
        script = "// generated program\n" + script
    path.write_text(script)
sys.exit(p.returncode)
