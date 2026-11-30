"""Execute one cell in a fresh directory. Only a compiler diagnostic can be a refusal."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests/board"))
import dotty
from harness import scalac_diagnostics, SUMMARY_NOTE

LEGS = ("jvm", "lean", "library", "interp")
ORACLES = ("scalac", "scalajs")


class Failure(Exception):
    pass


def unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Failure(f"duplicate key {k}")
        d[k] = v
    return d


def loads(text):
    return json.loads(text, object_pairs_hook=unique)


def load(path):
    return loads(path.read_text())


def run(args, directory, limit=120, cwd=None):
    args = list(map(str, args))
    try:
        p = subprocess.run(args, capture_output=True, text=True, cwd=cwd or directory, timeout=limit)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Failure(f"{args}: {exc}") from exc
    with (directory / "commands.jsonl").open("a") as log:
        print(json.dumps([args, p.returncode, p.stdout, p.stderr]), file=log)
    return p


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sources(cell):
    return sorted((HERE / "cases" / cell).glob("*.scala"))


def source_digest(cell):
    from products import CLIENTS, LIB_SOURCE
    files = sorted((HERE / "cases" / cell).iterdir())
    if cell in CLIENTS:
        files.append(LIB_SOURCE)
    return digest([[p.name, p.read_text()] for p in files if p.is_file()])


def result(phase, status, stdout="", diagnostics=(), error=""):
    return dict(phase=phase, status=status, stdout=stdout, diagnostics=list(diagnostics), error=error)


def workers_section(p, workers, label):
    present = "workers" in p.stderr.splitlines()
    if present != (workers > 1):
        raise Failure(f"{label} --threads {workers}: workers section {'present' if present else 'absent'}")


def without_timing(stderr):
    # The report's named sections have indented rows, including worker clocks.
    return re.sub(r"^(?:workers|macro reach|bodies typed|waits and holds|classpath|Java|"
                  r"library bodies|reach|emit|phases)\n(?:[ \t]+[^\n]*\n)*", "", stderr, flags=re.M)


def stage(args, status, stdout, stderr, directory, product=None):
    stderr = dotty.COLOUR.sub("", stderr)
    if "--time" in args:
        # A refused interpreter without a classpath prints an empty timing report after its diagnostics.
        if args[1:2] == ["interp"] and "--classpath" not in args and status == 1 and stderr.endswith("\n\n"):
            stderr = stderr[:-1]
        stderr = without_timing(stderr)
    if product:
        stderr = stderr.replace(str(product), product.name)
    if directory is not None:
        stderr = stderr.replace(str(directory) + "/", "")
    stderr = stderr.replace(str(ROOT) + "/", "")
    stderr = dotty.MASK.sub("@<hash>", stderr)
    if args[0] == "node":
        # node's excerpt of the failing line: its file and line, the code, the caret.
        stderr = re.sub(r"^\S+\.js:\d+\n[^\n]*\n[ \t]*\^+\n", "", stderr, flags=re.M)
        # The emitter's numbering of private fields in a thrown object's printed form.
        stderr = re.sub(r"\$p\d+\b", "$p", stderr)
    if args[0] in ("node", "java"):
        # A runtime's stack frames and version banner are the emitted layout's and the machine's, not the observation.
        stderr = re.sub(r"^[ \t]+at [^\n]*\n|^[ \t]+\.\.\. \d+ more\n|^Node\.js v[^\n]*\n?", "", stderr, flags=re.M)
    if args[0] == "java" and "java.lang.VerifyError:" in stderr:
        stderr = re.sub(r"@\d+", "@<offset>", stderr)
        stderr = re.sub(r"^    [0-9a-f]+: [0-9a-f ]+\n", "", stderr, flags=re.M)
    return dict(status=status, stdout=stdout, stderr=stderr)


def stage_records(directory, product):
    return [stage(*row, directory, product)
            for row in map(json.loads, (directory / "commands.jsonl").read_text().splitlines())]


def failure(p):
    raise Failure(f"{p.args} exited {p.returncode}\n{p.stdout}{p.stderr}")


def runtime(p, diagnostics):
    if p.returncode == 0 and not p.stderr and p.stdout.strip():
        return result("run", 0, p.stdout, diagnostics)
    if p.returncode == 1 and 'java.lang.VerifyError:' in p.stderr:
        error = stage(p.args, p.returncode, p.stdout, p.stderr, None)["stderr"]
        return result("runtime-error", 1, p.stdout, diagnostics, error.rstrip())
    thrown = re.search(r"^java\.lang\.[A-Za-z]+Exception: [^\n]+$", p.stderr, re.M)
    if p.returncode == 1 and thrown:
        return result("runtime-error", 1, p.stdout, diagnostics, thrown.group())
    failure(p)


def java_classes(cell, directory):
    files = sorted((HERE / "cases" / cell).glob("*.java"))
    if not files:
        return []
    classes = directory / "classes"
    classes.mkdir()
    p = run(["javac", "--release", "17", "-d", classes, *files], directory)
    if p.returncode:
        failure(p)
    return [classes]


def oracle(cell, leg, directory):
    js = leg == "scalajs"
    args = ["scala-cli", "--power", "package" if js else "compile", "-S", "3.8.4",
            "--server=false", "--offline", "--workspace", directory, "-color:never"]
    if js:
        args += ["--js", "--js-version", "1.22.0", "--js-mode", "fastLinkJS",
                 "--js-cli-on-jvm", "--js-cli-java-arg=-XX:ActiveProcessorCount=1", "-o", directory / "main.js"]
    else:
        args += ["--print-class-path"]
    if cell == "strict":
        args += ["-language:strictEquality"]
    from products import CLIENTS, compile_library
    classes = java_classes(cell, directory)
    if cell in CLIENTS:
        classes += [compile_library(directory, js)]
    if classes:
        args += ["--classpath", classes[0]]
    p = run(args + sources(cell), directory)
    stderr = dotty.COLOUR.sub("", p.stderr)
    boxes = scalac_diagnostics(stderr)
    boxes += [("warning", None, 0, 0, [s]) for s in stderr.splitlines() if SUMMARY_NOTE.match(s)]
    ds = []
    for sev, file, line, col, msg in boxes:
        if not msg or (file and not col):
            failure(p)
        comparable = dotty.comparable(sev, file, line, col, msg)
        if comparable:
            ds.append(comparable[0])
    if p.returncode:
        if p.returncode == 1 and any(d[0] == "error" for d in ds) and "Compilation failed" in stderr:
            return result("refused", 1, diagnostics=ds)
        # A linker diagnostic includes the entire chain of calls that made the method reachable.
        links = re.findall(r"^Referring to non-existent (?:method|class) [^\n]*(?:\n(?:  [^\n]+|involving instantiated classes:))*$", stderr, re.M)
        if js and p.returncode == 1 and links and "LinkingException: There were linking errors" in stderr:
            ds.extend(dotty.comparable("error", None, 0, 0, link.splitlines())[0] for link in links)
            return result("link-refused", 1, diagnostics=ds)
        failure(p)
    if any(d[0] == "error" for d in ds):
        failure(p)
    cmd = ["node", directory / "main.js"] if js else ["java", "-cp", p.stdout.strip(), "probe"]
    p = run(cmd, directory, 20)
    if p.returncode:
        failure(p)
    return runtime(p, ds)


def candidate(teq, lib, cell, leg, directory, workers=1, product=None):
    args = [teq, "interp"] if leg == "interp" else [teq, "compiler", "build"]
    args += sources(cell) + ["--threads", str(workers), "--diagnostics", directory / "diags"]
    if cell == "strict":
        args += ["--strict-equality"]
    classpath = java_classes(cell, directory)
    if product:
        classpath.append(product)
    if leg in ("jvm", "library"):
        args += ["--std=scala-library"]
    if classpath or leg in ("jvm", "library"):
        classpath.append(lib)
        args += ["--classpath", os.pathsep.join(map(str, classpath))]
    if leg == "jvm":
        args += ["--target", "jvm", "-o", directory / "main.jar"]
    elif leg != "interp":
        args += ["-o", directory / "main.js"]
    args += ["--time"]
    p = run(args, directory)
    issue = dotty.crashed(p.returncode, p.stderr)
    if issue:
        failure(p)
    if leg != "interp":
        workers_section(p, workers, "client")
    if not (directory / "diags").exists():
        failure(p)
    raw = [json.loads(s) for s in (directory / "diags").read_text().splitlines()]
    ds = [c for c, _ in dotty.teq_sequence(str(ROOT), raw)]
    if product:
        prefix = str(product).removeprefix(str(ROOT) + "/")
        ds = [(*d[:4], tuple(s.replace(prefix, product.name) for s in d[4])) for d in ds]
    errors = [d for d in ds if d[0] == "error"]
    if p.returncode == 1 and errors:
        return result("refused", 1, diagnostics=ds)
    if p.returncode == 3 and not errors and leg == "interp":
        error = without_timing(p.stderr).rstrip()
        if error.startswith("no builtin for "):
            return result("unsupported", 3, p.stdout, ds, error)
    if p.returncode or errors:
        failure(p)
    if leg == "interp":
        if not p.stdout.strip():
            failure(p)
        return result("run", 0, p.stdout, ds)
    cmd = ["node", directory / "main.js"]
    if leg == "jvm":
        cmd = ["java", "-cp", os.pathsep.join(map(str, [directory / "main.jar", *classpath])), "TeqMain"]
    return runtime(run(cmd, directory, 20), ds)
