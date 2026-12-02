"""Compile each module in a clean directory with the module suite's Scala CLI invocation."""
import json
import os
import re
import shutil
from pathlib import Path

from fixtures import HERE, ROOT, prepare, sources, uses_cli
import program_observation

CELL_SECONDS = 240
# A Scala CLI build of one module or of scalac's class path; the plugin's, the driver's and a view's build.
TOOL_SECONDS = 330
SMALL_TOOL_SECONDS = 90
# The batch capture: each of its cells is bounded by CELL_SECONDS, and a cold whole run of the suite over every
# fixture with four workers took 616 to 740 s at loads of 10 to 32.
BATCH_SECONDS = 3600

MODULE_BUILD = f"""
. tests/support/module-scalac.sh
out=$1
whole_file=1
shift
sl=$1 dest=$2 sroot=$3
shift 3
scalac "$sl" "$dest" {" ".join(program_observation.JVM_WORDS["scala-cli"])} \\
  --scalac-option -color:never --scalac-option -sourceroot --scalac-option "$sroot" "$@"
"""


def launched(what, args, limit, cwd=None):
    """One recorder process through the tables' one launcher; its bound and a failed exit are failures named by
    `what`. Returns the exit and both streams."""
    status, timed_out, stdout, stderr = program_observation.bounded(args, limit, cwd)
    if timed_out:
        raise ValueError(f"{what}: timed out at its bound of {limit} s")
    return status, stdout.decode(), stderr.decode()


def succeeded(what, args, limit, cwd=None):
    status, stdout, stderr = launched(what, args, limit, cwd)
    if status:
        raise ValueError(f"{what}: exit {status}: {(stdout + stderr)[-2000:]}")
    return stdout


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


def scalac_cli_stage(status, log):
    from observe import COLOUR, scalac_diagnostics
    rendering = re.sub(r"^ +(\d+ \|)", r"\1", COLOUR.sub("", log), flags=re.M)
    return {"exit": status, "diagnostics": [
        {"severity": level, "file": file, "line": line if file else None,
         "column": col if file else None, "message": list(message)}
        for level, file, line, col, message in scalac_diagnostics(rendering)]}


def compile_fixture(item, work, library):
    from observe import first_scalac_error
    name, fixture = item
    case = work / name
    case.mkdir()
    path, modules = prepare(fixture, case)
    outcome = {"stages": {}}
    for module, cp, files in builds(path, modules, case, library):
        if "refused" in outcome and module != "whole":
            continue
        args = ["bash", "-c", MODULE_BUILD, "module", work, cp, case / module, path, *(a for opt in plugin_args(work, case / (module + ".families"))
                                  for a in ("--scalac-option", opt)), *files]
        status, stdout, stderr = launched(f"{name}/{module}: scalac", args, TOOL_SECONDS, ROOT)
        log = stdout + stderr
        (case / f"{module}.log").write_text(log)
        outcome["stages"][module] = scalac_cli_stage(status, log)
        diag = scalac_result(f"{name}/{module}", status, first_scalac_error(log))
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
    diagnostics = {group: [] for group in statuses}
    for line in (raw / f"{name}.jsonl").read_text().splitlines():
        d = json.loads(line)
        group = d["group"]
        if type(group) is not int or group not in statuses:
            raise ValueError(f"{name}: diagnostic of unknown compiler group {group}")
        diagnostics[group].append(d)
    outcome = {"stages": {}}
    for group, module in enumerate(modules):
        diagnostic = None
        raw_error = next((d for d in diagnostics[group] if d["level"] == 2), None)
        if raw_error is not None:
            diagnostic = first_scalac_error(raw_error["rendered"])
            if diagnostic is None:
                raise ValueError(f"{name}/{module}: unread scalac error diagnostic")
            diagnostic["id"] = raw_error["id"]
        diag = scalac_result(f"{name}/{module}", statuses[group], diagnostic)
        entries = []
        for d in diagnostics[group]:
            file = d["file"]
            if file and Path(file).is_absolute():
                file = os.path.relpath(file, raw.parent if Path(file).is_relative_to(raw.parent) else ROOT)
            entries.append({"severity": ("info", "warning", "error")[d["level"]], "file": file,
                            "line": d["line"] + 1 if file else None, "column": d["column"] + 1 if file else None,
                            "id": d["id"], "message": d["message"].splitlines()})
        outcome["stages"][module] = {"exit": statuses[group], "diagnostics": entries}
        if diag:
            if module == "whole":
                outcome["whole_refused"] = diag
            elif "refused" not in outcome:
                outcome.update(refused=module, diagnostic=diag)
    return outcome


def prepare_plugin(work):
    if shutil.which("scala-cli") is None:
        raise ValueError("scalac missing: scala-cli not on PATH")
    compiler = succeeded("scalac 3.8.4's class path (gate_reader)",
                         ["bash", "-c", '. tests/support/gate-reader.sh && gate_reader "$1"', "compiler",
                          work / "compiler"], TOOL_SECONDS, ROOT).strip()
    plugin = work / "family-plugin"
    plugin.mkdir()
    succeeded("the member-families plugin's compilation",
              program_observation.jvm("java", "-cp", compiler, "dotty.tools.dotc.Main", "-classpath", compiler,
                                      "-d", plugin, HERE / "MemberFamilies.scala"), SMALL_TOOL_SECONDS)
    (plugin / "plugin.properties").write_text("pluginClass=members.MemberFamilies\n")
    return compiler


def compile_all(fixtures, work, library, jobs):
    """Scala CLI supplies the compiler; the board's reporter starts a clean compiler run for each module."""
    work.mkdir(parents=True, exist_ok=True)
    compiler = prepare_plugin(work)
    driver = work / "driver"
    reporter = ROOT / "tests/board/OracleCapture.java"
    driver.mkdir()
    succeeded("the capture driver's compilation",
              program_observation.jvm("javac", "-cp", compiler, "-d", driver, reporter), SMALL_TOOL_SECONDS)
    manifest, modules_by_name = [], {}
    for name, path in sorted(fixtures.items()):
        # Let Scala CLI interpret source directives, exactly as it does for tests/modules.
        if uses_cli(path):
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
    status, stdout, stderr = launched(f"scalac's batch capture of {', '.join(sorted(modules_by_name))}",
                                      program_observation.jvm(
                                          "java", "-Xmx4g", "-Xss2m", "-cp", cp, "OracleCapture", plan, raw,
                                          str(jobs), str(CELL_SECONDS), "javac", "--compiler-exit", "--messages"),
                                      BATCH_SECONDS)
    (work / "capture.log").write_text(stdout + stderr)
    if status:
        raise ValueError(f"scalac's batch capture: exit {status}; its output in {work / 'capture.log'}")
    for name, modules in modules_by_name.items():
        outcome = batch_outcome(raw, name, modules)
        (work / name / "outcome.json").write_text(json.dumps(outcome))
    print(f"scalac 3.8.4 compiled {len(fixtures)} fixture chains", flush=True)


def build(module, path, dest, parents, library, *, stage=None, work=None):
    from observe import read_teq_diagnostics

    dest.parent.mkdir(parents=True, exist_ok=True)
    diagnostic = dest.with_suffix(".diagnostics")
    module_root = (path / "sourceroots.txt").is_file() and (path / "sourceroots.txt").read_text().strip() == "module"
    teq = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()
    classpath = os.pathsep.join([str(library), *(os.path.relpath(p, dest.parent) for p in parents)])
    args = [teq, "compiler", "build", "--target", "jvm", "--products", dest.name,
            "--diagnostics", diagnostic, "--sourceroot", path / module if module_root else path,
            "--classpath", classpath, *sources(path, module)]
    try:
        status, timed_out, stdout, stderr = program_observation.bounded(args, CELL_SECONDS, dest.parent)
    except FileNotFoundError as exc:
        if exc.filename != str(teq) and exc.filename != teq:
            raise
        status, timed_out, stdout, stderr = "missing binary", False, b"", b""
    if timed_out:
        status = "timed out"
    records = read_teq_diagnostics(diagnostic, reader=json.loads) if diagnostic.is_file() else []
    stdout = stdout.decode("utf-8", "surrogateescape")
    stderr = stderr.decode("utf-8", "surrogateescape")
    if stage is not None:
        from stages import process
        stage.update(process(status, records, stdout, stderr, work))
    if isinstance(status, str):
        return {"failed": module, "kind": status}
    errors = [d for d in records if d["severity"] == "error"]
    log = stdout + stderr
    if status == 0:
        from observe import COLOUR
        from harness import teq_diagnostics
        if errors or any(d[0] == "error" for d in teq_diagnostics(COLOUR.sub("", log))):
            return {"failed": module, "kind": "exit 0 with error diagnostic"}
        if not (dest / "teq-products.json").is_file():
            raise ValueError(f"{path.name}/{module}: successful build missing product manifest")
        return None
    (dest.with_suffix(".log")).write_bytes(log.encode("utf-8", "surrogateescape"))
    if "has overflowed its stack" in log:
        return {"failed": module, "kind": "stack overflow"}
    if status < 0:
        return {"failed": module, "kind": f"signal {-status}"}
    if status == 101 and "panicked at" in log:
        return {"failed": module, "kind": "panic"}
    if status == 3:
        # The JVM backend writes these errors to stderr without a structured source position.
        lines = log.splitlines()
        if lines and lines[-1].endswith(("construct not supported by the JVM backend",
                                        "constructs not supported by the JVM backend")):
            first = next((i for i, line in enumerate(lines) if line.startswith("jvm backend: ")), None)
            if first is not None:
                end = next((i for i in range(first + 1, len(lines) - 1)
                            if lines[i].startswith("jvm backend: ")), len(lines) - 1)
                return {"refused": module, "diagnostic": {"severity": "error", "file": None,
                        "line": None, "column": None, "message": lines[first:end]}}
    if status != 1:
        return {"failed": module, "kind": f"exit {status}"}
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
        succeeded(f"{case.name}: the view of {parent.name}",
                  ["bash", "-ec", 'set -o pipefail; . tests/support/module-scalac.sh; view "$1" "$2"', "view",
                   parent, view], SMALL_TOOL_SECONDS, ROOT)
        views.append(view)
    return views


def capture_cross(path, m, case, library, libraries, views, plugin_work):
    from observe import Scope, first_scalac_error
    client = case / "over-teq" / m
    cp = os.pathsep.join(map(str, [library, *views]))
    status, stdout, stderr = launched(
        f"{path.name}/{m} over teq: scalac",
        ["bash", "-c", MODULE_BUILD, "module", case, cp, client, path,
         *(a for opt in plugin_args(plugin_work, case / "over-teq.families") for a in ("--scalac-option", opt)),
         *sources(path, m)], TOOL_SECONDS, ROOT)
    scope = Scope(views, client, libraries)
    log = stdout + stderr
    diag = scalac_result(f"{path.name}/{m} over teq", status, first_scalac_error(log))
    (case / "over-teq.stage.json").write_text(json.dumps(scalac_cli_stage(status, log)))
    return cross_rows(scope, m, diag)


def cross_rows(scope, module, diagnostic):
    from observe import disassemble, producer_rows
    if diagnostic:
        rows = [{"refused": module, "diagnostic": diagnostic}]
    else:
        rows = disassemble(scope) or [{"empty": True}]
    rows.append({"producer": producer_rows(scope, scope.parents.keys())})
    return rows
