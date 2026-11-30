"""Compile the neutral sources together, then start a fresh VM for every case."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from corpus import HERE, LEGS, OUT, ROOT, SCALA, SCALA_JS, applicable, encode, js_flags, node_stderr, package

sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import scala_library


class MissingScalaJS(ValueError):
    pass


def scalac(action, sources, flags, workspace):
    cmd = ["scala-cli", "--power", action, "-S", SCALA, "--server=false", "--workspace",
           workspace, "-color:never", *flags, *sources]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=workspace.parent)
    errors = re.search(r"^-- .*?Error:|^-- Error:|^\d+ errors? found$|^\[error\]", p.stderr + "\n" + p.stdout, re.M | re.I)
    if p.returncode == 1 and ("--js" in flags or "--dependency" in flags) and re.search(
            r"(?im)(?:Error downloading|could not resolve|not found:).*?(?:scalajs|scala-js)", p.stderr):
        raise MissingScalaJS("Scala.js dependencies unavailable for the pinned toolchain")
    if errors and p.returncode == 0:
        raise ValueError(f"scalac error diagnostic with exit 0: {p.stderr.strip()}")
    if p.returncode == 1 and not errors:
        raise ValueError(f"scalac exit 1 without an error diagnostic: {p.stderr.strip()}")
    if p.returncode:
        kind = "refused input" if p.returncode == 1 and errors else "failed"
        raise ValueError(f"scalac {kind} (exit {p.returncode}): {p.stderr.strip()}")
    return p


def platform(cases, work, js):
    start = time.monotonic()
    work.mkdir()
    selected = [c for c in cases.values() if applicable(c, "js-lean" if js else "jvm")]
    if not selected:
        return {}
    files = sorted({p for c in selected for p in (c.lib, c.source(js)) if p})
    if js:
        compiled = scalac("compile", files, [*js_flags(), "--print-class-path"], work / "build")
        classes, *jars = map(Path, compiled.stdout.strip().split(os.pathsep))
        if not classes.is_dir() or f"scalajs-scalalib_2.13-{SCALA}.jar" not in {p.name for p in jars}:
            raise ValueError(f"unexpected Scala.js target classpath: {compiled.stdout}")
        mains = {}
        for c in selected:
            packages = {package(p) for p in (c.lib, c.source(True)) if p}
            roots = [classes.joinpath(*pkg.split(".")) for pkg in sorted(packages)]
            inputs = [work / c.main(), c.main(), *roots]
            if mains.setdefault(c.main(), inputs) != inputs:
                raise ValueError(f"ambiguous inputs for {c.main()}")
        plan = work / "link.tsv"
        plan.write_text("".join("\t".join(map(str, fields)) + "\n" for fields in mains.values()))
        scalac("run", [HERE / "Link.scala", "--", plan, *jars],
               ["--dependency", "org.scala-js::scalajs-linker:" + SCALA_JS,
                "--java-opt", "-XX:ActiveProcessorCount=4"], work / "linker")
    else:
        dest = work / "classes"
        scalac("compile", files, ["-d", dest], work / "build")
    def execute(c):
        cmd = ["node", work / c.main() / "main.js"] if js else ["java", "-cp", str(dest) + os.pathsep + scala_library(), c.main()]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        stderr = node_stderr(p.stderr) if js else p.stderr
        overflow = js and c.name == "publication" and p.returncode == 1 and stderr == "RangeError: Maximum call stack size exceeded"
        if not overflow and (p.returncode or stderr):
            raise ValueError(f"{c.name} oracle exit {p.returncode}: {p.stderr}")
        return c.name, dict(compile=0, execution=p.returncode, stdout=p.stdout,
                            stderr=stderr, **c.transcript(p.stdout))
    with ThreadPoolExecutor(6) as pool:
        results = dict(pool.map(execute, selected))
    print(f"{'Scala.js' if js else 'JVM'}: executed {len(results)} cases in {time.monotonic()-start:.1f}s", flush=True)
    return results


def capture(cases, path, allow_no_js=False):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(platform, cases, work / label, js) for label, js in (("jvm", False), ("js", True))]
            jvm = jobs[0].result()
            missing = None
            try:
                js = jobs[1].result()
            except MissingScalaJS as e:
                if not allow_no_js:
                    raise
                js = {}
                missing = str(e)
        lines = ["# case\tleg\toracle"]
        for name, c in sorted(cases.items()):
            differs = name in jvm and name in js and jvm[name] != js[name]
            for leg in LEGS:
                record = c.identity(leg)
                if missing and leg.startswith("js"):
                    record.update(scope="no oracle", reason=missing)
                elif applicable(c, leg):
                    record.update((js if leg.startswith("js") else jvm)[name])
                    record["scope"] = "platform-defined" if differs else c.platforms
                else:
                    record.update(scope="no counterpart", reason="JavaScript field observation")
                lines.append("\t".join([name, leg, encode(record)]))
        staged = work / "expected.tsv"
        staged.write_text("\n".join(lines) + "\n")
        from records import read
        read(staged, cases)
        staged.replace(path)
        if missing:
            print(f"Scala.js: {2*len(cases)} cells with no oracle: {missing}")
        print(f"scalac {SCALA}: recorded {len(lines)-1} cells for {len(cases)} cases")
