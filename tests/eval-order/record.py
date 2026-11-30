"""Capture each JVM compilation separately, then link one dispatcher over the accepted cells."""
import os
from pathlib import Path
import re
import shutil
import subprocess

from table import BOUND, LIB, OUT, RECORDS, ROOT, VERSION, load_records, process, require, save, validate
from harness import scalac_diagnostics
import oracle


def record(cells, which):
    leg = "scalac-jvm" if which == "scalac" else "scalajs"
    RECORDS.mkdir(exist_ok=True)
    for path in RECORDS.glob(f"*.{leg}.json"):
        path.unlink()
    work = OUT / leg
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    capture = jvm_records if which == "scalac" else js_records
    for name, compile_record, run in capture(cells, work):
        record = dict(cell=name, leg=leg, version=VERSION[leg], source_sha256=cells[name], compile=compile_record)
        if run is not None:
            record["run"] = run
        validate(record, cells, leg)
        save(RECORDS / f"{name}.{leg}.json", record)
    records = load_records(cells, leg)
    print(f"eval-order: {leg}: {len(records)} records, {sum('run' in r for r, _ in records.values())} accepted")


def jvm_records(cells, work):
    jars = work / "jars"
    jars.mkdir()
    cp = subprocess.check_output([os.getenv("COURSIER", "cs"), "fetch", "--classpath",
                                  f"org.scala-lang:scala3-compiler_3:{VERSION['scalac-jvm']}"], text=True, timeout=BOUND)
    for jar in map(Path, cp.strip().split(os.pathsep)):
        (jars / jar.name).symlink_to(jar.resolve())
    classes = work / "classes"
    classes.mkdir()
    subprocess.run(["javac", "-cp", f"{jars}/*", "-d", classes, "tests/board/OracleCapture.java", ROOT / "Capture.java"],
                   check=True, timeout=BOUND)
    options = {}
    for name in cells:
        products = work / name
        products.mkdir()
        options[name] = ["-classpath", str(LIB), "-color:never", "-deprecation", "-d", str(products),
                         str(ROOT / "cells" / name / "Main.scala")]
    manifest = work / "arguments.tsv"
    manifest.write_text("".join(name + "\t" + "\x1f".join(args) + "\n" for name, args in options.items()))
    raw = work / "raw"
    raw.mkdir()
    cmd = ["java", "-Xss4m", "-cp", f"{classes}:{jars}/*", "Capture", str(manifest), str(raw), str(BOUND)]
    with (work / "capture.log").open("w") as log:
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=1780)
    require(result.returncode == 0, f"scalac recorder exited {result.returncode}: see {work}/capture.log")
    for name, args in options.items():
        code = int((raw / f"{name}.exit").read_text())
        raw_diags = oracle.raw_records(str(raw), name)
        diagnostics = oracle.entry_diagnostics(raw_diags)
        for d, original in zip(diagnostics, (d for d in raw_diags if d["console"]), strict=True):
            d["rendered"] = original["rendered"].splitlines()
        products = work / name
        compiled = {"command": cmd, "options": args, "exit": code, "signal": None, "timed_out": False,
                    "missing_artifact": code == 0 and not (products / name / "Main.class").is_file(),
                    "diagnostics": diagnostics}
        run = None if code or compiled["missing_artifact"] else process(["java", "-cp", f"{products}:{LIB}", f"{name}.Main"])
        yield name, compiled, run


def js_records(cells, work):
    records = load_records(cells, "scalac-jvm")
    sources = work / "sources"
    sources.mkdir()
    accepted = [n for n in cells if "run" in records[n][0]]
    for name in accepted:
        directory = sources / name
        directory.mkdir()
        shutil.copyfile(ROOT / "cells" / name / "Main.scala", directory / "Main.scala")
    cases = "".join(f'    case "{n}" => {n}.Main.main(Array.empty[String])\n' for n in accepted)
    (sources / "Dispatch.scala").write_text(
        "object Dispatch:\n  def main(args: Array[String]): Unit = scala.scalajs.js.Dynamic.global.process.argv.selectDynamic(\"2\").asInstanceOf[String] match\n" + cases)
    bundle = work / "cells.js"
    cmd = ["env", "JDK_JAVA_OPTIONS=-Xss4m", "scala-cli", "--power", "package", "--js", "--js-version", VERSION["scalajs"], "-S", VERSION["scalac-jvm"],
           "--server=false", "-color:never", "-deprecation", "--main-class", "Dispatch", str(sources), "-o", str(bundle)]
    result = process(cmd)
    log = "\n".join(result["stdout"] + result["stderr"])
    (work / "package.log").write_text(log)
    require(result["exit"] == 0 and bundle.is_file(), f"Scala.js package failed: {log}")
    diagnostics = {name: [] for name in accepted}
    for section in re.split(r"(?=^-- )", log, flags=re.M):
        for sev, file, line, col, msg in scalac_diagnostics(section):
            path = re.search(r"/([^/]+)/Main\.scala:", section.splitlines()[0])
            require(path and path[1] in diagnostics, f"unattributed diagnostic: {section}")
            diagnostics[path[1]].append(dict(severity=sev, file=file, line=line, column=col, message=list(msg)))
    for name in cells:
        if name in diagnostics:
            compiled = dict(command=cmd, exit=0, signal=None, timed_out=False, missing_artifact=False,
                            diagnostics=diagnostics[name])
            yield name, compiled, process(["node", bundle, name])
        else:
            yield name, dict(records[name][0]["compile"], diagnostics_from="scalac-jvm"), None
