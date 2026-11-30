"""Build each client with its selected producer and run it in isolation."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess

from capture import scala_library, scalac
from corpus import JDK_RELEASE, ROOT, digest, encode, engine_free, js_flags, node_stderr, package


def libraries(cases, work):
    paths = {}
    for scope in ("both", "js"):
        files = sorted({c.lib for c in cases.values() if c.lib and c.platforms == scope and c.origin == "library"})
        if files:
            dest = work / ("library-" + scope)
            scalac("compile", files, [*(js_flags() if scope == "js" else []), "-d", dest], work / ("build-" + scope))
            for f in files:
                package_dir = Path(*package(f).split("."))
                outputs = dest / package_dir
                if not any(outputs.glob("*.tasty")) or not any(outputs.glob("*.class")):
                    raise ValueError(f"scalac produced no library for {f.name}")
                paths[f] = work / ("classes-" + f.stem)
                shutil.copytree(outputs, paths[f] / package_dir)
    return paths


def invoke(cmd, work, compiler=False):
    diag = work / "diagnostics"
    if compiler:
        diag.unlink(missing_ok=True)
        cmd = [*cmd, "--diagnostics", diag]
    try:
        p = subprocess.run(cmd, cwd=work, text=True, errors="replace", capture_output=True,
                           timeout=float(os.environ.get("LIBRARY_VALS_SECONDS", 45)))
    except subprocess.TimeoutExpired:
        return dict(status="timeout", code=None, stdout="", stderr="")
    except FileNotFoundError:
        if not compiler:
            raise
        return dict(status="missing binary", code=None, stdout="", stderr="")
    status = "ok"
    diagnostics = []
    if p.returncode < 0:
        status = "signal " + signal.Signals(-p.returncode).name
    elif compiler and p.returncode and "panicked at" in p.stderr:
        status = "panic"
    elif compiler:
        diagnostics = [json.loads(s) for s in diag.read_text().splitlines()] if diag.exists() else []
        errors = [d["message"] for d in diagnostics if d["severity"] == "error"]
        # The interpreter can discover an error while evaluating an imported body.
        rendered = re.search(r"^(?:[^\n]*?: )?error: (.+)$", p.stderr, re.M)
        if not errors and rendered:
            errors = [rendered[1]]
        if errors and p.returncode == 1:
            status = "wrong refusal: " + errors[0].splitlines()[0]
        elif errors:
            status = f"error diagnostic with exit {p.returncode}"
        elif cmd[1] == "interp" and p.returncode == 1 and p.stderr.startswith('Exception in thread "main" '):
            status = "runtime exit 1"
        elif p.returncode:
            status = f"compiler exit {p.returncode} without error diagnostic"
        elif not diag.exists():
            raise ValueError("compiler succeeded without diagnostics stream")
    elif p.returncode:
        status = "runtime exit " + str(p.returncode)
    result = dict(status=status, code=p.returncode, stdout=p.stdout, stderr=p.stderr)
    if compiler:
        result["diagnostics"] = diagnostics
    return result


def observe(c, leg, binary, version, paths, work):
    work.mkdir()
    js = leg.startswith("js")
    jar = scala_library()
    entry = c.source(js)
    cp = [jar] if leg in ("jvm", "js-library") else []
    sources = [entry]
    mode = ["--std=" + ("lean" if leg == "js-lean" else "scala-library")] if js else []
    if leg == "jvm":
        mode = ["--target", "jvm"]
    r = dict(c.identity(leg), consumer=version, compiler=version, linker=version,
             target_library=Path(jar).name if cp else "teq lean " + version,
             producer="scalac 3.8.4" if c.origin == "library" else version, execution=None)
    if c.lib and c.origin == "library":
        cp.insert(0, str(paths[c.lib]))
    if c.origin == "product":
        products = work / "products"
        produce = ["compiler", "build" if leg == "jvm" else "check", *mode, "--products", products,
                   "--release", str(JDK_RELEASE)]
        if cp:
            produce += ["--classpath", os.pathsep.join(cp)]
        r["production"] = invoke([binary, *produce, c.lib], work, True)
        if r["production"]["status"] != "ok":
            r["compile"] = None
            return r
        if not (products / "teq-products.json").exists():
            raise ValueError("no product manifest")
        cp.insert(0, str(products))
    elif c.lib and c.origin == "source":
        sources.insert(0, c.lib)
    options = (["--classpath", os.pathsep.join(cp)] if cp else []) + ["--release", str(JDK_RELEASE)]
    dest = work / ("main.js" if js else "main.jar")
    action = ["interp"] if leg == "interp" else ["compiler", "build", *mode, "-o", dest]
    r["compile"] = invoke([binary, *action, *options, *sources], work, True)
    if leg == "interp" and r["compile"]["status"] in ("ok", "runtime exit 1"):
        result = r["compile"]
        stderr = result["stderr"]
        for diagnostic in result["diagnostics"]:
            if diagnostic.get("shown"):
                stderr = stderr.replace(diagnostic["shown"], "", 1)
        r["execution"] = dict(status=result["status"], code=result["code"], stdout=result["stdout"], stderr=stderr)
        r["compile"] = dict(status="ok", code=0, diagnostics=result["diagnostics"],
                            stdout="", stderr=result["stderr"].removesuffix(stderr) if stderr else result["stderr"])
    elif r["compile"]["status"] != "ok":
        return r
    else:
        if not dest.is_file():
            raise ValueError(f"compiler omitted {dest.name}")
        cmd = ["node", dest] if js else ["java", "-cp", os.pathsep.join([str(dest), *cp]), "TeqMain"]
        r["execution"] = invoke(cmd, work)
    r.update(c.transcript(r["execution"]["stdout"]))
    return r


def fingerprint(got, work):
    """What this compiler did, as a listed line binds it beside scalac's record: each stage's status, every error
    it reported (the diagnostics stream's messages whole, and each error its stderr renders), and the execution's
    exit, stdout and stderr. Only what differs between two runs of one binary is normalised: the run's directories,
    and an uncaught overflow's trace and engine version (node_stderr)."""
    def plain(text):
        for path, name in ((work, "<work>"), (ROOT, "<root>"), (Path.home(), "<home>")):
            text = text.replace(str(path), name)
        return text
    seen = {}
    for stage in ("production", "compile"):
        if got.get(stage):
            result = got[stage]
            # The stage's stderr also reports its own timings: of it, only the errors it renders.
            seen[stage] = [result["status"],
                           [plain(d["message"]) for d in result.get("diagnostics", []) if d["severity"] == "error"],
                           [plain(e) for e in re.findall(r"^(?:[^\n]*?: )?error: .+$", result["stderr"], re.M)]]
    if p := got.get("execution"):
        stderr = node_stderr(p["stderr"]) if got["target"].startswith("js") else engine_free(p["stderr"])
        seen["execution"] = [p["code"], plain(p["stdout"]), plain(stderr)]
    return digest(encode(seen).encode())


def difference(want, got):
    for stage in ("production", "compile"):
        if stage in got and got[stage]["status"] != "ok":
            return got[stage]["status"]
    p = got["execution"]
    if p is None:
        raise ValueError(f"omitted execution {c.name}")
    stderr = node_stderr(p["stderr"]) if want["target"].startswith("js") else p["stderr"]
    if p["code"] != want["execution"] or stderr != want["stderr"]:
        detail = re.search(r"^(?:TypeError|RangeError|ReferenceError|Error|Exception in thread)[^\n]*", stderr, re.M)
        if p["status"].startswith("signal") or p["status"] == "timeout":
            return p["status"]
        return f"wrong value: {p['status']}: " + (detail[0] if detail else "different execution or stderr")
    if p["stdout"] == want["stdout"]:
        return None
    lines = got["values"]
    if any(got["effects"][e] is not None and got["effects"][e] < n for e, n in want["effects"].items()):
        kind = "effect lost"
    elif want["effects"] and Counter(lines) == Counter(want["values"]):
        kind = "effect moved"
    else:
        kind = "wrong value"
    return f"{kind}: expected {want['values']!r}, got {lines!r}"
