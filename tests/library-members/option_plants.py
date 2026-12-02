"""Exercise the argument lists of the module build, batch reporter and class reader."""
import os
from pathlib import Path
import shutil
from unittest.mock import patch

import capture
from fixtures import ROOT, fixtures
from observe import Libraries, Scope, disassemble, producer_rows
from option_probe import call, wrappers
from product_cache import ProductCache
from program_observation import JVM_WORDS, jvm


def script(path, body):
    path.write_text("#!/usr/bin/env python3\n" + body)
    path.chmod(0o755)
    return path


def plants(root, library):
    root.mkdir()
    name = "calibration"
    source = fixtures()[name]
    work = root / "batch"
    case = work / name
    compiler = str(root / "compiler-classpath")
    basic = [("--power",), ("-S", "3.8.4"), ("--jvm", "system"), ("--server=false",), ("--offline",), ("-q",)]
    reporter = script(root / "reporter", """import subprocess, sys
from pathlib import Path
plan, raw, workers, limit, javac, mode, messages = sys.argv[sys.argv.index("OracleCapture") + 1:]
name, groups = Path(plan).read_text().rstrip("\\n").split("\\t")
statuses = []
for i, args in enumerate(groups.split("\\x1e")):
    subprocess.run(["batch-scalac", *args.split("\\x1f")], check=True)
    statuses.append(f"{i}\\tscalac\\tok\\t\\n")
(Path(raw) / (name + ".status")).write_text("".join(statuses))
(Path(raw) / (name + ".jsonl")).write_text("")
""")
    driver = work / "driver"
    plugin = work / "family-plugin"
    commands = [
        call("scala-cli", "compiler classpath", [*basic, ("--workspace", work / "compiler"), ("--print-class-path",),
                                                  ("--dep", "org.scala-lang:scala3-compiler_3:3.8.4")], compiler),
        call("java", "family plugin scalac", [("-cp", compiler), ("-classpath", compiler), ("-d", plugin)]),
        call("javac", "reporter javac", [("-cp", compiler), ("-d", driver)]),
        call("java", "batch reporter", [("-Xmx4g",), ("-Xss2m",), ("-cp", os.pathsep.join((str(driver), compiler))),
                                        ("3",), (str(capture.CELL_SECONDS),), ("javac",), ("--compiler-exit",), ("--messages",)],
             delegate=reporter),
    ]
    for module in ("a", "b", "whole"):
        cp = os.pathsep.join(map(str, [library, case / "a"])) if module == "b" else str(library)
        commands.append(call("batch-scalac", "batch scalac " + module, [
            (f"-Xplugin:{plugin}",), (f"-P:member-families:{case / (module + '.families')}",),
            ("-color:never",), ("-sourceroot", source), ("-classpath", cp), ("-d", case / module)]))
    with wrappers(root / "batch-tools", commands) as receipts:
        capture.compile_all({name: source}, work, library, 3)
    yield from receipts

    work = root / "cli"
    work.mkdir()
    case = work / name
    views = [case / "view" / "a"]
    commands = []
    for i, (leg, parents, dest, facts) in enumerate([
            ("a", [], case / "a", "a.families"), ("b", [case / "a"], case / "b", "b.families"),
            ("whole", [], case / "whole", "whole.families"), ("cross client", views, case / "over-teq/b", "over-teq.families")]):
        workspace = root / f"workspace-{i}"
        commands.append(call("mktemp", "module workspace " + leg, [], str(workspace)))
        workspace.mkdir()
        cp = os.pathsep.join(map(str, [library, *parents]))
        commands.append(call("scala-cli", "CLI " + leg, [*basic, ("--workspace", workspace), ("--classpath", cp),
            ("-d", dest), ("--scalac-option", "-color:never"), ("--scalac-option", "-sourceroot", "--scalac-option", source),
            ("--scalac-option", f"-Xplugin:{work / 'family-plugin'}"),
            ("--scalac-option", f"-P:member-families:{case / facts}")]))
    with wrappers(root / "cli-tools", commands) as receipts:
        capture.compile_fixture((name, source), work, library)
        capture.capture_cross(source, "b", case, library, None, views, work)
    yield from receipts

    tools = root / "teq-tools"
    for leg, module, parents, dest in [
            ("producer", "a", [], root / "teq/a"),
            ("client on scalac", "b", [case / "a"], case / "client"),
            ("client on teq", "b", [root / "teq/a"], root / "teq/b")]:
        cp = os.pathsep.join([str(library), *(os.path.relpath(p, dest.parent) for p in parents)])
        cmd = call("teq", leg, [("--target", "jvm"), ("--products", dest.name), ("--diagnostics", dest.with_suffix(".diagnostics")),
                                ("--sourceroot", source), ("--classpath", cp)], status=79)
        directory = tools.with_name(leg)
        with wrappers(directory, [cmd]) as receipts, patch.dict(os.environ, TEQ=str(directory / "teq")):
            result = capture.build(module, source, dest, parents, library)
            if result != {"failed": module, "kind": "exit 79"}:
                raise ValueError(f"{leg}: unexpected probe exit: {result}")
        yield from receipts

    client = root / "client"
    java = root / "Probe.java"
    java.write_text("public class Probe {}")
    capture.succeeded("javac", jvm("javac", "-d", client, java), 60)
    reader = script(root / "reader", f"""import sys, subprocess, base64
print("", flush=True)
for line in sys.stdin:
    args = line.rstrip("\\n").split("\\t")
    data = subprocess.check_output([args[0], *{JVM_WORDS["javap"]!r}, *args[1:]])
    print(base64.b64encode(data).decode(), flush=True)
""")
    javap = shutil.which("javap")
    if not javap:
        raise ValueError("javap missing")
    calls = [call("java", "cache JDK version", [("-version",)], "test JDK"),
             call("java", "class reader", [("-Xmx768m",)], delegate=reader),
             call("javap", "client javap", [("-p",), ("-s",), ("-c",), ("-v",)], delegate=javap),
             call("javap", "producer javap", [("-p",), ("-s",)], delegate=javap)]
    with wrappers(root / "reader-tools", calls) as receipts:
        ProductCache(root, library, {}, {})
        libraries = Libraries(library)
        try:
            disassemble(Scope([], client, libraries))
            producer_rows(Scope([client], root / "empty", libraries), {"Probe"})
        finally:
            libraries.close()
    yield from receipts


def sourceroot_plant(work, library, records, declarations):
    import re

    source = fixtures()["calibration"]
    compiler = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()
    wrapper = script(work / "without-sourceroot", """import os, sys
args = sys.argv[1:]
i = args.index("--sourceroot")
del args[i:i + 2]
os.execv(os.environ["REAL_TEQ"], [os.environ["REAL_TEQ"], *args])
""")

    def source_path(product):
        data = capture.succeeded("teq tasty", [compiler, "tasty", "--positions", product / "calibration/H.tasty"],
                                 60)
        path, = re.findall(r"^\d+ PACKAGE \d+ \.\. \d+(?: point \d+)? (.+)$", data, re.M)
        return path

    reference = work / "reference"
    cache = ProductCache(reference, library, records, declarations)
    cache.prepare_products([("calibration", source)], 1)
    expected = source_path(reference / "products/calibration/a")
    if expected != "a/H.scala":
        raise ValueError(f"batch scalac producer source expected a/H.scala, observed {expected}")
    observed = []
    for tool, leg in ((compiler, "control"), (wrapper, "drop")):
        dest = work / leg / "a"
        with patch.dict(os.environ, TEQ=str(tool), REAL_TEQ=str(compiler)):
            result = capture.build("a", source, dest, [], library)
        if result:
            raise ValueError(f"{leg} source-root build: {result}")
        observed.append(source_path(dest))
    if observed != [expected, str(source / "a/H.scala")]:
        raise ValueError(f"unexpected source roots of calibration.H: {observed}")
    print(f"source-root drop: calibration.H source expected {observed[0]}, observed {observed[1]}")
