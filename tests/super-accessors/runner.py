import hashlib
import json
import os
import shlex
import subprocess
import sys
import zipfile

from cells import TESTS

sys.path.insert(0, str(TESTS / "board"))
from dotty import comparable, crashed, scala_library, teq_sequence
from harness import SUMMARY_NOTE, scalac_diagnostics, teq_diagnostics


class Failure(ValueError):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def process(work, args, limit=90):
    cmd = list(map(str, args))
    env = None
    if cmd[0] in ("scala-cli", "javap"):
        # These JVMs compile or disassemble one small program each.
        env = os.environ.copy()
        env.setdefault("JAVA_TOOL_OPTIONS", "-XX:TieredStopAtLevel=1")
    with (work / "commands.log").open("a") as log:
        print(shlex.join(cmd), file=log, flush=True)
        try:
            p = subprocess.run(cmd, cwd=work, timeout=limit, env=env, capture_output=True, text=True)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Failure(f"{work.name}: {exc}") from exc
        print(f"exit {p.returncode}\n{p.stdout}{p.stderr}", file=log)
    return p


def required(work, args):
    p = process(work, args)
    if p.returncode:
        raise Failure(f"{work.name}: {p.args} exited {p.returncode}\n{p.stdout}{p.stderr}")
    return p.stdout


def scala(version):
    return ["scala-cli", "--power", "compile", "-S", version, "--server=false", "--offline",
            "--suppress-experimental-warning"]


def pack(jar, files, root):
    with zipfile.ZipFile(jar, "w") as archive:
        for path in sorted(files):
            archive.writestr(zipfile.ZipInfo(path.relative_to(root).as_posix()), path.read_bytes())


def producer(work, version, source="Library.scala", name="library", deps=()):
    classes = work / (name + "-classes")
    classes.mkdir()
    java = sorted(work.glob("*.java"))
    if java:
        required(work, ["javac", "--release", "8", "-d", classes, *java])
    cp = os.pathsep.join([str(classes), *deps])
    required(work, [*scala(version), "-nowarn", "--classpath", cp, source, "-d", classes])
    jar = work / (name + ".jar")
    pack(jar, (p for p in classes.rglob("*") if p.is_file()), classes)
    return jar


def record(stage, status, output, diagnostic):
    return dict(stage=stage, status=status, output=output, diagnostic=diagnostic)


def teq_command(binary, verb, flags, threads=None):
    args = [binary, "interp"] if verb == "interp" else [binary, "compiler", "build", "--target", "jvm"]
    if threads is not None:
        args.extend(["--threads", str(threads)])
    return [*args, "--no-cache", *flags]


def compilation(work, cmd, oracle=False, limit=90, workers=None):
    if workers is not None:
        cmd = [*cmd, "--time"]
    path = work / "diagnostics.jsonl"
    if not oracle:
        path.unlink(missing_ok=True)
        cmd = [*cmd, "--diagnostics", path.name]
    p = process(work, cmd, limit)
    errors = p.stdout + p.stderr
    if crashed(p.returncode, errors) or (oracle and p.returncode not in (0, 1)):
        raise Failure(f"{work.name}: abnormal compiler exit {p.returncode}\n{errors}")
    if workers is not None:
        sections = p.stderr.splitlines()
        if "classpath" not in sections:
            raise Failure(f"{work.name}: missing JVM timing report")
        present = "workers" in sections
        if present != (workers > 1):
            state = "present" if present else "absent"
            raise Failure(f"{work.name}: --threads {workers}: workers section {state}")
    if oracle:
        parsed = scalac_diagnostics(errors)
        parsed.extend(("warning", None, 0, 0, [line]) for line in errors.splitlines() if SUMMARY_NOTE.match(line))
        diags = [comparable(*d) for d in parsed]
    else:
        diags = teq_sequence(str(work), [json.loads(line) for line in path.read_text().splitlines()])
        if not diags and p.returncode:
            diags = [comparable(*d) for d in teq_diagnostics(p.stderr)]
    first = next((list(d[0][:4]) + [list(d[0][4])] for d in diags if d), None)
    if p.returncode and not first:
        raise Failure(f"{work.name}: compiler exited {p.returncode} without a diagnostic\n{errors}")
    return record("compile", p.returncode, p.stdout, first)


def execute(work, cp, main):
    p = process(work, ["java", "-Xss2m", "-XX:TieredStopAtLevel=1", "-cp", cp, main], 25)
    if p.returncode:
        lines = p.stderr.splitlines()
        if p.returncode != 1 or not lines or not lines[0].startswith('Exception in thread "main" '):
            raise Failure(f"{work.name}: JVM exited {p.returncode}\n{p.stderr}")
        return record("run", p.returncode, p.stdout, ["exception", None, 0, 0, [lines[0]]])
    if p.stderr:
        raise Failure(f"{work.name}: unexpected JVM stderr\n{p.stderr}")
    return record("run", 0, p.stdout, None)


class Run:
    def __init__(self, work, cell, binary):
        self.work = work
        self.cell = cell
        self.binary = binary
        self.library = scala_library()
        self.jars = []
        self.oracles = {}
        self.products = {}
        self.builds = {}
        self.inspections = {}
        self.results = {}

    def jars_cp(self):
        if not self.jars:
            for source, name, version in self.cell.jar_modules:
                self.jars.append(producer(self.work, version, source, name, deps=self.jars).name)
        return os.pathsep.join(self.jars)

    def product(self, threads):
        if threads not in self.products:
            out = f"products-{threads}"
            root = self.work / out
            if root.exists():
                raise Failure(f"{self.cell.kind}: producer destination already exists: {out}")
            built = compilation(self.work, teq_command(self.binary, "build", [
                "--all-mains", "--products", out, "Library.scala"], threads), workers=threads)
            if built["status"]:
                raise Failure(f"{self.cell.kind}: required product failed: {built}")
            manifest = root / "teq-products.json"
            if not manifest.is_file():
                raise Failure(f"{self.cell.kind}: producer did not write {out}/teq-products.json")
            entries = json.loads(manifest.read_text())["products"]
            if not entries or {entry["source"] for entry in entries} != {"Library.scala"}:
                raise Failure(f"{self.cell.kind}: {out} manifest does not describe Library.scala")
            self.products[threads] = out
        return self.products[threads]

    def sources(self):
        return [name for name in ("Library.scala", "Client.scala") if (self.work / name).is_file()]

    def oracle(self, leg):
        variant = oracle_build(leg)
        split = variant == "scalac-jar"
        if variant not in self.oracles:
            cp = self.jars_cp() if split else ""
            flags = ["--classpath", cp, "Client.scala"] if split else self.sources()
            cmd = [*scala("3.8.4"), "-color:never", *flags, "-d", variant]
            self.oracles[variant] = self.jvm(cmd, variant, cp, oracle=True)
        return self.oracles[variant]

    def jvm(self, cmd, out, cp, oracle=False, workers=None):
        built = compilation(self.work, cmd, oracle, workers=workers)
        self.builds[out] = built["status"]
        if built["status"]:
            return built
        if out in ("jvm", "scalac-jar"):
            for jar in self.jars:
                with zipfile.ZipFile(self.work / jar) as archive:
                    overlap = sorted(name for name in archive.namelist() if name.endswith(".class")
                                     and (self.work / out / name).is_file())
                if overlap:
                    raise Failure(f"{self.cell.kind}/{out}: client emitted classes from {jar}: {', '.join(overlap)}")
        classpath = os.pathsep.join(filter(None, (out, cp, self.library)))
        result = execute(self.work, classpath, "Main" if oracle else "TeqMain")
        if result["diagnostic"] is None:
            result["diagnostic"] = built["diagnostic"]
        return result

    def actual(self, leg):
        if leg in self.results:
            return self.results[leg]
        cp = ""
        threads = None
        if leg in ("jvm", "interp-jar"):
            cp = self.jars_cp()
        elif "product" in leg:
            threads = 8 if leg.endswith("-8") else 1
            cp = self.product(threads)
        flags = ["--classpath", cp + os.pathsep + self.library, "Client.scala"] if cp else self.sources()
        if leg.startswith("interp-"):
            result = compilation(self.work, teq_command(self.binary, "interp", flags, threads))
            if not result["status"]:
                result["stage"] = "run"
        else:
            cmd = teq_command(self.binary, "build", [*flags, "-o", leg], threads)
            result = self.jvm(cmd, leg, cp, workers=threads)
        self.results[leg] = result
        return result


def oracle_build(leg):
    return "scalac-source" if leg in ("whole", "interp-source") else "scalac-jar"


def client_build(leg):
    return {"interp-jar": "jvm", "interp-source": "whole", "interp-product": "product-1",
            "interp-product-8": "product-8"}.get(leg, leg)
