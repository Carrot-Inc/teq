"""Read the selected alternatives from TASTy, and their lowering and reached bodies from the executables."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

from measure import Failure, HERE, dotty, failure, result, run, sources, stage
from products import LIB_SOURCE
from pickles import ROOT_NAMES, selections as raw_selections

EXPORT = "--add-exports=java.base/jdk.internal.org.objectweb.asm=ALL-UNNAMED"


def checked(cmd, directory):
    p = run(cmd, directory)
    if p.returncode:
        failure(p)
    return p.stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def member(target):
    path = target.partition(":")[0]
    method = path.rsplit(".", 1)[-1].split("$extension")[0].removesuffix("$")
    if method in ROOT_NAMES or method.split("$$super$")[-1] in ROOT_NAMES:
        return True
    if method in ("$eq$eq", "$bang$eq", "$hash$hash"):
        return True
    owner = path.rpartition(".")[0]
    if owner == "scala/runtime/BoxesRunTime":
        return method.startswith(("equals", "hashFrom"))
    if owner in ("scala/runtime/Statics", "scala/runtime/jvm$package$"):
        return method in ("equal", "anyHash", "mix", "mixLast", "finalizeHash",
                          "doubleHash", "floatHash", "longHash")
    return method == "_toString" and owner.rstrip("$") == "scala/runtime/ScalaRunTime"


def javap(classpath, names, directory):
    listing = checked(["javap", "-classpath", classpath, "-p", "-c", *names], directory)
    calls = []
    owner = method = ""
    last_string = None
    for line in listing.splitlines():
        header = re.match(r"^[^ ].*?\b(?:class|interface) ([\w.$]+)", line)
        if header:
            owner, method = header[1], ""
            last_string = None
        elif line == "  static {};":
            method = "<clinit>"
            last_string = None
        elif re.match(r"^  \S.*\(.*\).*;", line):
            method = line.strip()
            last_string = None
        elif ins := re.match(r"\s*\d+:\s+(\w+)\s*(.*)", line):
            op, arg = ins.groups()
            operand = arg.partition("//")[2].strip()
            ref, _, target = operand.partition(" ")
            if op in ("ldc", "ldc_w") and ref == "String":
                last_string = target
            elif op.startswith("invoke") and ref in ("Method", "InterfaceMethod"):
                name = target.partition(":")[0].rsplit(".", 1)[-1]
                reflective = name in ("applyDynamic", "selectDynamic")
                if not (reflective or member(target)):
                    continue
                if "." not in target.partition(":")[0]:
                    target = owner + "." + target
                row = [owner, method, op, ref, target]
                if reflective:
                    row.append(last_string)
                calls.append(row)
            elif op in ("instanceof", "checkcast"):
                calls.append([owner, method, op, ref, target])
            elif op.startswith("if_acmp") or op in ("monitorenter", "monitorexit"):
                calls.append([owner, method, op])
    return calls


def interp_binding(cell, stderr, refused):
    phases = re.search(r"^phases\n((?:[ \t]+[^\n]*\n?)*)", stderr, re.M)
    if phases is None and refused:
        return {"source_lines": None}
    lines = phases and re.search(r"^[ \t]+lines[ \t]+([0-9,]+)$", phases[1], re.M)
    if not lines:
        raise Failure("interp: missing phases lines")
    count = int(lines[1].replace(",", ""))
    expected = 0
    for path in sources(cell):
        data = path.read_bytes()
        expected += data.count(b"\n") + bool(data and not data.endswith(b"\n"))
    if count != expected:
        raise Failure(f"interp: phases reported {count} source lines, expected {expected}")
    return {"source_lines": count}


def marked(cmd, directory, observation):
    p = run(cmd, directory, 20)
    if p.returncode != observation["status"] or p.stdout != observation["stdout"]:
        failure(p)
    markers = [s[6:] for s in p.stderr.splitlines() if s.startswith("@body ")]
    if observation["phase"] == "run" and any(not s.startswith("@body ") for s in p.stderr.splitlines()):
        failure(p)
    return markers


def js_calls(script, traced, cell, directory):
    names = {"Main$package", "probe"}
    for p in [*sources(cell), LIB_SOURCE]:
        names.update(re.findall(r"\b(?:def|class|trait|enum|object)\s+(\w+)", p.read_text()))
    out = checked(["node", "--expose-internals", HERE / "javascript.cjs", script, traced, *sorted(names)], directory)
    return json.loads(out)


class Bindings:
    def __init__(self, teq, directory):
        self.teq = teq
        self.directory = directory
        self.inspections = {}
        self.typed_inputs = {}
        self.reader = checked(["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false", "--offline",
                               "--workspace", directory / "reader", "--print-class-path", HERE / "Selections.scala"], directory).strip()
        agent = directory / "agent"
        agent.mkdir()
        checked(["javac", EXPORT, "-d", agent, HERE / "Bodies.java"], directory)
        manifest = directory / "MANIFEST.MF"
        manifest.write_text("Premain-Class: Bodies\n")
        self.agent = directory / "bodies.jar"
        checked(["jar", "cfm", self.agent, manifest, "-C", agent, "."], directory)

    def selections(self, directory, pickles, dependencies, api=False):
        files = sorted(pickles.glob("*.tasty"))
        if not files:
            raise Failure(f"no pickles in {pickles}")
        entries = {p.name: sha(p.read_bytes()) for p in files}
        dependencies = [Path(p) for p in dependencies]
        key = (api, tuple(entries.items()), tuple((p.name, sha(p.read_bytes())) for dep in dependencies if dep.is_dir()
                                             for p in sorted(dep.glob("*.class"))))
        if key not in self.inspections:
            cp = os.pathsep.join(map(str, [pickles, *dependencies]))
            args = ["java", "-cp", self.reader, "Selections", cp, *files]
            text = checked(args + (["--api"] if api else []), directory)
            rows = [s.split("\t") for s in text.splitlines()]
            if any(len(row) != (5 if row[0] == "API" else 9) for row in rows):
                raise Failure(f"malformed selection in {directory}: {text}")
            self.inspections[key] = rows
        return self.inspections[key]

    def product(self, directory, producer):
        path = directory / producer
        rows = self.selections(directory, path, [], api=True)
        calls = [row for row in rows if row[0] != "API"]
        nodes = checked([self.teq, "tasty", "--nodes", path / "RootCalls.tasty"], directory)
        if not nodes.startswith("0\t-\tPACKAGE\t"):
            raise Failure(f"unread pickle {path}")
        return dict(selections=calls, declarations=[row[1:] for row in rows if row[0] == "API"])

    def executable(self, cell, leg, directory, observation):
        refused = observation["phase"] == "refused"
        if refused and leg != "interp":
            return {}
        history = [json.loads(line) for line in (directory / "commands.jsonl").read_text().splitlines()]
        if leg == "interp":
            stderr = next(row[3] for row in history if row[0][1:2] == ["interp"])
            return interp_binding(cell, stderr, refused)
        build = next(row[0] for row in history if row[0][1:3] == ["compiler", "build"])
        command = history[-1][0]
        if leg == "jvm":
            jar = directory / "main.jar"
            with zipfile.ZipFile(jar) as archive:
                classes = sorted(n[:-6] for n in archive.namelist() if n.endswith(".class") and "/" not in n)
            classes += [p.stem for p in sorted((directory / "classes").glob("*.class"))]
            calls = javap(command[2], classes, directory)
            trace = marked(["java", EXPORT, f"-javaagent:{self.agent}", *command[1:]], directory, observation)
        else:
            script = directory / "main.js"
            traced = directory / "marked.js"
            calls = js_calls(script, traced, cell, directory)
            trace = marked(["node", traced], directory, observation)
        product = directory / "typed"
        args = build[3:]
        del args[args.index("-o"):args.index("-o") + 2]
        del args[args.index("--diagnostics"):args.index("--diagnostics") + 2]
        deps = args[args.index("--classpath") + 1].split(os.pathsep) if "--classpath" in args else []
        checked([self.teq, "compiler", "check", *args, "--sourceroot", sources(cell)[0].parent, "--products", product], directory)
        selections = []
        paths = sorted(product.glob("*.tasty"))
        if not paths:
            raise Failure(f"no typed products for {cell}/{leg}")
        for path in paths:
            dump = checked([self.teq, "tasty", "--nodes", path], directory)
            selections.extend(raw_selections(path.name, dump))
        key = str(directory.relative_to(self.directory))
        self.typed_inputs[key] = product, deps
        return dict(selections=selections, instructions=calls, bodies=trace)


    def instantiated(self, records):
        groups = {}
        for key, (path, deps) in self.typed_inputs.items():
            if key not in records:
                continue
            files = sorted(path.glob("*.tasty"))
            inputs = files + [p for dep in map(Path, deps) if dep.is_dir()
                              for p in sorted(dep.iterdir()) if p.suffix in (".class", ".tasty")]
            identity = tuple((p.name, sha(p.read_bytes())) for p in inputs)
            groups.setdefault(identity, []).append(key)

        def inspect(keys):
            product, deps = self.typed_inputs[keys[0]]
            cp = os.pathsep.join([str(product), *deps])
            p = run(["java", "-cp", self.reader, "Selections", cp, *sorted(product.glob("*.tasty"))], product.parent)
            if not p.returncode:
                rows = [s.split("\t") for s in p.stdout.splitlines()]
                if any(len(row) != 9 for row in rows):
                    failure(p)
                return keys, {"instantiated": rows}
            # ReadTasty has no source text to put in the diagnostic box of a separate product.
            diagnostic = re.fullmatch(r"-- Error: ([^\n]+):(\d+):(\d+) -*\n(.+ at readTasty)\n1 error found\s*", p.stderr, re.S)
            if p.returncode != 1 or not diagnostic or p.stdout:
                failure(p)
            file, line, col, message = diagnostic.groups()
            diag = dotty.comparable("error", Path(file).name, int(line), int(col) + 1, message.splitlines())[0]
            return keys, {"reader": result("refused", p.returncode, diagnostics=[diag]),
                          "reader_stage": stage(p.args, p.returncode, p.stdout, p.stderr, product.parent)}

        with ThreadPoolExecutor(max_workers=3) as pool:
            for keys, value in pool.map(inspect, groups.values()):
                for key in keys:
                    records[key].update(json.loads(json.dumps(value)))

    def oracle(self, cell, leg, directory, observation):
        if observation["phase"] == "refused":
            return {}
        paths = list(directory.glob(".scala-build/*/classes/main"))
        if len(paths) != 1:
            raise Failure(f"expected one compilation output for {cell}/{leg}, found {paths}")
        classes = paths[0]
        deps = [p for p in (directory / "oracle-library", directory / "classes") if p.is_dir()]
        calls = self.selections(directory, classes, deps)
        record = {"selections": calls}
        if observation["phase"] == "link-refused":
            return record
        commands = [json.loads(s)[0] for s in (directory / "commands.jsonl").read_text().splitlines()]
        if leg == "scalac":
            launch = next(cmd for cmd in commands if cmd[0] == "java" and cmd[-1] == "probe")
            names = [p.stem for p in sorted(classes.glob("*.class"))]
            names += [p.stem for p in sorted((directory / "classes").glob("*.class"))]
            record["instructions"] = javap(launch[2], names, directory)
            record["bodies"] = marked(["java", EXPORT, f"-javaagent:{self.agent}", *launch[1:]], directory, observation)
        else:
            traced = directory / "marked.js"
            record["instructions"] = js_calls(directory / "main.js", traced, cell, directory)
            record["bodies"] = marked(["node", traced], directory, observation)
        return record
