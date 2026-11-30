"""Compile independent rows with dotc.Main in one JVM per platform. Link each JS entry point separately."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from check import HERE, ROOT, SCALA, diagnostic, observation, runtime, validate, version, warning_option
from harness import scalac_diagnostics

OUT = ROOT / "out"
CLI = ["scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--jvm", "system", "--offline", "-q"]


def call(args, timeout=180, **kwargs):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, **kwargs)


def oracle_call(args, **kwargs):
    proc = call(args, **kwargs)
    if proc.returncode < 0:
        raise ValueError(f"{args[0]} killed by signal {-proc.returncode}")
    return proc


def checked(args, **kwargs):
    p = oracle_call(args, **kwargs)
    if p.returncode:
        raise ValueError(f"{args[0]} exited {p.returncode}\n{p.stderr.decode()}{p.stdout.decode()}")
    return p.stdout.decode().strip()


def classpath(work, *opts):
    source = work / "Classpath.scala"
    source.write_text("object Classpath\n")
    return checked([*CLI, source, *opts, "--print-class-path"]).splitlines()[-1].split(os.pathsep)[1:]


def sources(row):
    return sorted(row.glob("*.scala"))


def read_diagnostic(d):
    rendered = d["rendered"]
    if d["file"] is None:
        return diagnostic(d["id"], None, None, None, rendered.strip().splitlines())
    parsed = scalac_diagnostics(rendered)
    if len(parsed) == 1 and parsed[0][3] and parsed[0][4]:
        _, file, line, col, lines = parsed[0]
    else:
        # A wide source-line gutter also indents the box. Read its caret and message.
        frames = [s.partition("|")[2] for s in rendered.splitlines()[1:] if "|" in s]
        pos = next(i for i, s in enumerate(frames) if re.fullmatch(r"\s*\^+\s*", s))
        lines = [s.strip() for s in frames[pos + 1:] if s.strip()]
        file, line, col = Path(d["file"]).name, d["line"] + 1, d["startColumn"] + 1
    return diagnostic(d["id"], file, line, col, list(lines))


def capture(platform, rows, work, compiler, cp):
    manifest = []
    for row, spec in rows.items():
        root = work / row.name
        root.mkdir()
        classes = root / "classes"
        classes.mkdir()
        path = list(cp)
        groups = []
        flags = ["-color:never"] + (["-scalajs"] if platform == "js" else [])
        if lib := spec["library"]:
            library = root / "lib"
            library.mkdir()
            files = [row / f for f in lib["files"]]
            if all(p.suffix == ".java" for p in files):
                checked(["javac", "-d", library, *files])
            else:
                groups.append([*flags, "-classpath", os.pathsep.join(path), "-d", library, *lib["options"], *files])
            path.insert(0, str(library))
        groups.append([*flags, "-classpath", os.pathsep.join(path), "-d", classes, *spec["options"], *sources(row)])
        manifest.append(row.name + "\t" + "\x1e".join("\x1f".join(map(str, args)) for args in groups))
    jobs = work / "jobs"
    jobs.write_text("\n".join(manifest) + "\n")
    # Keep dotc on one thread: equal-distance DidYouMean candidates can tie in hash-set iteration order.
    checked(["java", "-Xmx3g", "-XX:ActiveProcessorCount=4", "-cp", compiler, "RowCompiler", work], timeout=1750)


def result(platform, row, spec, work, cp, linker):
    key = row.name
    if platform not in spec.get("platforms", ["jvm", "js"]):
        return {"unavailable": "a row of " + " and ".join(spec["platforms"]) + " alone, as its row.json declares"}
    root = work / key
    status = (work / (key + ".status")).read_text().splitlines()
    groups = 2 if spec["library"] and any(f.endswith(".scala") for f in spec["library"]["files"]) else 1
    if len(status) != groups or any(s != "0" for s in status[:-1]) or status[-1] not in ("0", "1"):
        raise ValueError(f"{key}: incomplete compilation or library failure: {status}")
    errors, warnings = [], []
    for line in (work / (key + ".jsonl")).read_text().splitlines():
        d = json.loads(line)
        if d["level"] < 1:
            continue
        if d["group"] != len(status) - 1:
            if d["level"] == 2:
                raise ValueError(f"{key}: library compilation failed: {d['rendered']}")
            continue
        item = read_diagnostic(d)
        if d["kind"] == "MigrationWarning":
            item["severity"] = "migration warning"
        (errors if d["level"] == 2 else warnings).append(item)
    observed = observation(int(status[-1]), errors, warnings, warning_option(spec["options"]))
    if status[-1] == "1":
        if observed["kind"] == "value":
            raise ValueError(f"{key}/{platform}: scalac refused without a diagnostic")
        return observed
    path = [str(root / "classes"), *([str(root / "lib")] if spec["library"] else []), *cp]
    if platform == "jvm":
        cmd = ["java", "-XX:-UsePerfData", "-cp", os.pathsep.join(path), spec["main"]]
    else:
        js = root / "js"
        js.mkdir()
        linked = oracle_call([*linker, "--outputDir", js, "--mainMethod", spec["main"] + ".main", "--fastOpt",
                       "--moduleKind", "NoModule", "--moduleSplitStyle", "FewestModules", "--esVersion", "ES2015", *path])
        if linked.returncode:
            raise ValueError(f"{key}: linker failed\n{(linked.stderr + linked.stdout).decode()}")
        cmd = ["node", js / "main.js"]
    proc = oracle_call([*cmd, *spec["args"]])
    runtime(observed, proc)
    if proc.returncode and proc.stderr.strip() and not observed["exception"]:
        raise ValueError(f"{key}/{platform}: run exited {proc.returncode}\n{proc.stderr.decode()}")
    if observed["kind"] == "warning":
        observed["exit"] = int(status[-1])
    return observed


def record(work):
    rows = {p: json.loads((p / "row.json").read_text()) for p in sorted((HERE / "rows").iterdir())}
    tools = classpath(work, "--dep", "org.scala-lang:scala3-compiler_3:" + SCALA)
    lib = next(s for s in tools if Path(s).name == f"scala-library-{SCALA}.jar")
    compiler = os.pathsep.join([str(work), *tools])
    checked(["javac", "-cp", compiler, "-d", work, ROOT / "tests/board/OracleCapture.java", HERE / "RowCompiler.java"])
    js_cp = classpath(work, "--js", "--js-version", "1.22.0")
    linker = [os.environ["SCALAJS_LD"]] if "SCALAJS_LD" in os.environ else [
        "java", "-XX:ActiveProcessorCount=2", "-cp",
        os.pathsep.join(classpath(work, "--dep", "org.virtuslab.scala-cli:scalajscli_3:1.22.0.1")),
        "org.scalajs.cli.Scalajsld"]
    if "1.22.0" not in checked([*linker, "--version"]):
        raise ValueError("expected Scala.js 1.22.0 linker")
    records = {}
    for platform, cp in [("jvm", [lib]), ("js", js_cp)]:
        dest = work / platform
        dest.mkdir()
        capture(platform, rows, dest, compiler, cp)
        def observe(row):
            data = result(platform, row, rows[row], dest, cp, linker)
            validate(data)
            return {"id": row.name, "platform": platform, **data}
        with ThreadPoolExecutor(max_workers=4) as pool:
            for data in pool.map(observe, rows):
                records[data["id"], platform] = data
        print(f"scalac-rows: {platform} recorded {len(rows)} rows", flush=True)
    return "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in
                   [version(), *(records[row.name, p] for row in rows for p in ("jvm", "js"))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        data = record(Path(tmp))
    path = HERE / "scalac.jsonl"
    if args.check:
        saved = path.read_bytes()
        if saved != data.encode():
            from difflib import unified_diff
            print("".join(unified_diff(saved.decode().splitlines(True), data.splitlines(True),
                                       fromfile="scalac.jsonl", tofile="fresh", n=0)), end="")
            raise SystemExit("scalac-rows: fresh records differ")
    else:
        path.write_bytes(data.encode())
    print(f"scalac-rows: {len(data.splitlines()) - 1} platform records {'match' if args.check else 'written'}")
