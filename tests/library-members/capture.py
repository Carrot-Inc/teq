"""Compile each module in a clean directory with the module suite's Scala CLI invocation."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from fixtures import HERE, ROOT, prepare, sources

CELL_SECONDS = 240

MODULE_BUILD = """
. tests/support/module-scalac.sh
out=$1
whole_file=1
shift
sl=$1 dest=$2 sroot=$3
shift 3
scalac "$sl" "$dest" --scalac-option -color:never --scalac-option -sourceroot --scalac-option "$sroot" "$@"
"""


def plugin_args(work, output):
    return [f"-Xplugin:{work / 'family-plugin'}", f"-P:member-families:{output}"]


def builds(path, modules, case, library):
    parents, combined = [], []
    for module in modules:
        files = sources(path, module)
        combined.extend(files)
        yield module, os.pathsep.join(map(str, [library, *parents])), files
        parents.append(case / module)
    yield "whole", str(library), combined


def located(diagnostic):
    return (diagnostic and diagnostic.get("file") and type(diagnostic.get("line")) is int
            and diagnostic["line"] > 0 and type(diagnostic.get("column")) is int
            and diagnostic["column"] > 0 and any(diagnostic.get("message", [])))


def teq_position(error):
    from observe import TEQ_HEAD
    # render_shown records a library Place rendered in "file", or a source path with line and col.
    head = TEQ_HEAD.fullmatch(error.get("shown", "").partition("\n")[0])
    if not head or head[4] != "error" or not head[1] or min(int(head[2]), int(head[3])) < 1:
        return False
    if "line" in error or "col" in error:
        return (error.get("file"), error.get("line"), error.get("col")) == (head[1], int(head[2]), int(head[3]))
    return error.get("file") == f"{head[1]}:{head[2]}:{head[3]}"


def scalac_result(cell, status, diagnostic):
    if status == 0 and diagnostic is None:
        return None
    if status == 0:
        raise ValueError(f"{cell}: scalac exit 0 with error diagnostic")
    if status != 1:
        raise ValueError(f"{cell}: scalac process exit {status}")
    if not located(diagnostic):
        raise ValueError(f"{cell}: scalac exit 1 without located diagnostic")
    return diagnostic


def compile_fixture(item, work, library):
    from observe import first_scalac_error
    name, fixture = item
    case = work / name
    case.mkdir()
    path, modules = prepare(fixture, case)
    outcome = {}
    for module, cp, files in builds(path, modules, case, library):
        if "refused" in outcome and module != "whole":
            continue
        args = ["bash", "-c", MODULE_BUILD, "module", work, cp, case / module, path, *(a for opt in plugin_args(work, case / (module + ".families"))
                                  for a in ("--scalac-option", opt)), *files]
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=330)
        log = result.stdout + result.stderr
        (case / f"{module}.log").write_text(log)
        diag = scalac_result(f"{name}/{module}", result.returncode, first_scalac_error(log))
        if diag:
            if module == "whole":
                outcome["whole_refused"] = diag
            else:
                outcome.update(refused=module, diagnostic=diag)
    (case / "outcome.json").write_text(json.dumps(outcome))
    return f"{name} captured"


def read_status(path, modules):
    statuses = {}
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) != 4 or not fields[0].isdecimal() or fields[1] != "scalac":
            raise ValueError(f"{path.name}: malformed process record {line!r}")
        group = int(fields[0])
        if group >= len(modules):
            raise ValueError(f"{path.name}: unknown process cell {group}")
        if group in statuses:
            raise ValueError(f"{path.name}: duplicated process record {group}")
        if fields[2] not in {"ok", "exit 1"}:
            raise ValueError(f"{path.name}/{modules[group]}: scalac process {fields[2]} {fields[3]}")
        statuses[group] = int(fields[2] == "exit 1")
    if missing := set(range(len(modules))) - statuses.keys():
        raise ValueError(f"{path.name}: missing process record {sorted(missing)}")
    return statuses


def batch_outcome(raw, name, modules):
    from observe import first_scalac_error
    statuses = read_status(raw / f"{name}.status", modules)
    first_errors = {}
    for line in (raw / f"{name}.jsonl").read_text().splitlines():
        d = json.loads(line)
        group = d["group"]
        if type(group) is not int or group not in statuses:
            raise ValueError(f"{name}: diagnostic of unknown compiler group {group}")
        if d["level"] == 2 and group not in first_errors:
            first_errors[group] = d
    outcome = {}
    for group, module in enumerate(modules):
        diagnostic = None
        if group in first_errors:
            raw_error = first_errors[group]
            diagnostic = first_scalac_error(raw_error["rendered"])
            if diagnostic is None:
                raise ValueError(f"{name}/{module}: unread scalac error diagnostic")
            diagnostic["id"] = raw_error["id"]
        diag = scalac_result(f"{name}/{module}", statuses[group], diagnostic)
        if diag:
            if module == "whole":
                outcome["whole_refused"] = diag
            elif "refused" not in outcome:
                outcome.update(refused=module, diagnostic=diag)
    return outcome


def prepare_plugin(work):
    if shutil.which("scala-cli") is None:
        raise ValueError("scalac missing: scala-cli not on PATH")
    launch = subprocess.run(["bash", "-c", '. tests/support/gate-reader.sh && gate_reader "$1"',
                             "compiler", work / "compiler"], cwd=ROOT, capture_output=True,
                            text=True, timeout=330, check=True)
    compiler = launch.stdout.strip()
    plugin = work / "family-plugin"
    plugin.mkdir()
    subprocess.run(["java", "-cp", compiler, "dotty.tools.dotc.Main", "-classpath", compiler, "-d", plugin,
                    HERE / "MemberFamilies.scala"], check=True, timeout=90)
    (plugin / "plugin.properties").write_text("pluginClass=members.MemberFamilies\n")
    return compiler


def compile_all(fixtures, work, library, jobs):
    """Scala CLI supplies the compiler; the board's reporter starts a clean compiler run for each module."""
    work.mkdir(parents=True, exist_ok=True)
    compiler = prepare_plugin(work)
    driver = work / "driver"
    reporter = ROOT / "tests/board/OracleCapture.java"
    driver.mkdir()
    subprocess.run(["javac", "-cp", compiler, "-d", driver, reporter], check=True, timeout=90)
    manifest, modules_by_name = [], {}
    for name, path in sorted(fixtures.items()):
        # Let Scala CLI interpret source directives, exactly as it does for tests/modules.
        if any(line.lstrip().startswith("//>") for f in path.glob("**/*.scala")
               for line in f.read_text().splitlines()):
            print(compile_fixture((name, path), work, library), flush=True)
            continue
        case = work / name
        case.mkdir()
        path, modules = prepare(path, case)
        modules_by_name[name] = [*modules, "whole"]
        groups = []
        for module, cp, files in builds(path, modules, case, library):
            product = case / module
            product.mkdir()
            args = [*plugin_args(work, case / (module + ".families")), "-color:never", "-sourceroot", str(path), "-classpath", cp, "-d", str(product),
                    *map(str, files)]
            groups.append("\x1f".join(args))
        manifest.append(name + "\t" + "\x1e".join(groups))
    plan = work / "manifest.tsv"
    plan.write_text("\n".join(manifest) + "\n")
    raw = work / "diagnostics"
    raw.mkdir()
    cp = os.pathsep.join((str(driver), compiler))
    subprocess.run(["java", "-Xmx4g", "-Xss2m", "-cp", cp, "OracleCapture", plan, raw,
                    str(jobs), str(CELL_SECONDS), "javac", "--compiler-exit"], check=True)
    for name, modules in modules_by_name.items():
        outcome = batch_outcome(raw, name, modules)
        (work / name / "outcome.json").write_text(json.dumps(outcome))
    print(f"scalac 3.8.4 compiled {len(fixtures)} fixture chains", flush=True)


def build(module, path, dest, parents, library):
    dest.parent.mkdir(parents=True, exist_ok=True)
    diagnostic = dest.with_suffix(".diagnostics")
    module_root = (path / "sourceroots.txt").is_file() and (path / "sourceroots.txt").read_text().strip() == "module"
    teq = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()
    classpath = os.pathsep.join([str(library), *(os.path.relpath(p, dest.parent) for p in parents)])
    args = [teq, "compiler", "build", "--target", "jvm", "--products", dest.name,
            "--diagnostics", diagnostic, "--sourceroot", path / module if module_root else path,
            "--classpath", classpath, *sources(path, module)]
    try:
        p = subprocess.run(args, cwd=dest.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=CELL_SECONDS)
    except FileNotFoundError as exc:
        if exc.filename != str(teq) and exc.filename != teq:
            raise
        return {"failed": module, "kind": "missing binary"}
    except subprocess.TimeoutExpired:
        return {"failed": module, "kind": "timed out"}
    errors = []
    if p.returncode in (0, 1) and diagnostic.is_file():
        errors = [d for line in diagnostic.read_text().splitlines() if (d := json.loads(line)).get("severity") == "error"]
    if p.returncode == 0:
        from observe import COLOUR
        from harness import teq_diagnostics
        if errors or any(d[0] == "error" for d in teq_diagnostics(COLOUR.sub("", p.stdout))):
            return {"failed": module, "kind": "exit 0 with error diagnostic"}
        if not (dest / "teq-products.json").is_file():
            raise ValueError(f"{path.name}/{module}: successful build missing product manifest")
        return None
    (dest.with_suffix(".log")).write_text(p.stdout)
    if "has overflowed its stack" in p.stdout:
        return {"failed": module, "kind": "stack overflow"}
    if p.returncode < 0:
        return {"failed": module, "kind": f"signal {-p.returncode}"}
    if p.returncode == 101 and "panicked at" in p.stdout:
        return {"failed": module, "kind": "panic"}
    if p.returncode == 3:
        # The JVM backend writes these errors to stderr without a structured source position.
        lines = p.stdout.splitlines()
        if lines and lines[-1].endswith(("construct not supported by the JVM backend",
                                        "constructs not supported by the JVM backend")):
            first = next((i for i, line in enumerate(lines) if line.startswith("jvm backend: ")), None)
            if first is not None:
                end = next((i for i in range(first + 1, len(lines) - 1)
                            if lines[i].startswith("jvm backend: ")), len(lines) - 1)
                return {"refused": module, "diagnostic": {"severity": "error", "file": None,
                        "line": None, "column": None, "message": lines[first:end]}}
    if p.returncode != 1:
        return {"failed": module, "kind": f"exit {p.returncode}"}
    if errors:
        d = errors[0]
        diag = {"severity": "error", "file": Path(d["file"]).name if d.get("file") else None,
                "line": d.get("line"), "column": d.get("col"),
                "message": d["message"].replace(str(ROOT) + "/", "").splitlines()}
        if teq_position(d) and any(diag["message"]):
            return {"refused": module, "diagnostic": diag}
    return {"failed": module, "kind": "exit 1 without located diagnostic"}


def cross_client(path, modules, case, library, libraries):
    """scalac's client of the other product, with only its producer-owned files on the class path."""
    parents = []
    for m in modules[:-1]:
        parent = case / "teq" / m
        error = build(m, path, parent, parents, library)
        if error:
            return [{"producer_refused": error}]
        parents.append(parent)
    views = producer_views(parents, case)
    return capture_cross(path, modules[-1], case, library, libraries, views, case.parent)


def producer_views(parents, case):
    views = []
    for parent in parents:
        view = case / "view" / parent.name
        subprocess.run(["bash", "-ec", 'set -o pipefail; . tests/support/module-scalac.sh; view "$1" "$2"',
                        "view", parent, view], cwd=ROOT, check=True, timeout=90)
        views.append(view)
    return views


def capture_cross(path, m, case, library, libraries, views, plugin_work):
    from observe import Scope, disassemble, first_scalac_error, producer_rows
    client = case / "over-teq" / m
    cp = os.pathsep.join(map(str, [library, *views]))
    launch = subprocess.run(["bash", "-c", MODULE_BUILD, "module", case, cp, client, path, *(a for opt in plugin_args(plugin_work, case / "over-teq.families")
                                 for a in ("--scalac-option", opt)), *sources(path, m)],
                            cwd=ROOT, capture_output=True, text=True, timeout=330)
    scope = Scope(views, client, libraries)
    diag = scalac_result(f"{path.name}/{m} over teq", launch.returncode, first_scalac_error(launch.stdout + launch.stderr))
    if diag:
        rows = [{"refused": m, "diagnostic": diag}]
    else:
        rows = disassemble(scope) or [{"empty": True}]
    rows.append({"producer": producer_rows(scope, scope.parents.keys())})
    return rows
