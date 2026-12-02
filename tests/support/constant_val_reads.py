"""Constant val reads on two Scala 3.8.4 oracles and four teq legs.
The anonymous object's inferred type is P, so o.m and case o.m also read through the parent.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from unittest.mock import patch

from leg_options import proof_options, write_wrapper
from program_table import scalac_diagnostics, verdict
from recorded_table import check_names, differences, load, save

FIXTURES = Path(__file__).resolve().parents[1] / "constant-val-reads"
LEGS = ("js-lean", "js-sl", "interp", "jvm")
ORACLES = ("scalac", "scalajs")
ORACLE_HEADER = "Scala 3.8.4 / Scala.js 1.22.0 oracle status"
NAMED = ("Mix", "Both", "Traits", "Columns", "Concrete", "Dispatch", "DispatchBridge",
         "DispatchNoBridge", "DispatchSplit", "AbstractRedeclared", "TraitInherited", "ConstructorReads", "Effects", "Exported", "Folding",
         "JSClass", "Owners", "OwnFields", "ParentlessReflected", "Reflected", "Invisible", "Page", "OverrideFinal", "ValueMember",
         "ProductReaders", "InlineReads", "FloatConstructor")
# Programs whose read runs inside a macro, at compile time, beside the same read at run time: a macro file and a main,
# under tests/constant-val-reads/macros/<name>/.
MACROS = ("MacroProductElement", "MacroPolymorphicNamesake", "MacroOverloadNamesake", "MacroProductReaders", "MacroOverloadCall",
          "FloatConstructorMacro")
# The line of a macro program that reads at run time; its others read inside the macro.
RUN_TIME_LINE = {"MacroProductElement": "2", "MacroPolymorphicNamesake": "2", "MacroOverloadNamesake": "2", "MacroOverloadCall": "2"}
DISPATCH = ("DispatchBridge", "DispatchNoBridge", "DispatchSplit")
ANCESTORS = {"AncestorK": "K", "AncestorT1K": "T1 with K", "AncestorKT1": "K with T1"}
INTEROP = {"Exported", "OwnFields", "JSClass"}
BEFORE = "package session\nclass X extends P\n"

PARENTS = {  # the parent's member, and whether the parent's constructor reads it
    "abstract_val": "trait P {{ val m: {t}; println(\"ctor \" + m) }}",
    "concrete_val": "abstract class P {{ val m: {t} = {other}; println(\"ctor \" + m) }}",
    "abstract_def": "trait P {{ def m: {t}; println(\"ctor \" + m) }}",
    "concrete_def": "abstract class P {{ def m: {t} = {other}; println(\"ctor \" + m) }}",
}
DECLS = {  # the owner's val: inferred constant, written literal type, written widened type (no constant), non-constant
    "inferred": "final val m = {v}",
    "literal": "final val m: {lit} = {v}",
    "widened": "final val m: {t} = {v}",
    "nonconstant": "final val m = identity({v})",
}
OWNERS = ("object", "class", "anon", "enum_case")
VALUES = {"string": ("String", '"x"', '"o"'), "int": ("Int", "3", "1")}


def program(owner, parent, decl, value):
    t, v, other = VALUES[value]
    p = PARENTS[parent].format(t=t, other=other)
    over = "override " if parent.startswith("concrete") else ""
    member = over + DECLS[decl].format(v=v, t=t, lit=v)
    if owner == "object":
        defs, make = [f"object O extends P {{ {member} }}"], "O"
    elif owner == "class":
        defs, make = [f"class O extends P {{ {member} }}"], "new O"
    elif owner == "anon":
        defs, make = [], f"new P {{ {member} }}"
    else:  # an enum's body: its singleton case's value holds the member
        defs, make = [f"enum E extends P {{ case A; {member} }}"], "E.A"
    reads = [
        f"val o = {make}",
        "val p: P = o",
        'println("parent " + p.m)',
        'println("own " + o.m)',
        f'println("pattern " + ({v} match {{ case o.m => "yes"; case _ => "no" }}))' if decl in ("inferred", "literal") else 'println("pattern -")',
    ]
    return "\n".join([p, *defs,
                      "@main def run(): Unit = {", *("  " + r for r in reads), "}", ""])


def cells():
    for owner, parent, decl, value in product(OWNERS, PARENTS, DECLS, VALUES):
        yield f"{owner}_{parent}_{decl}_{value}", program(owner, parent, decl, value)


def sources(root):
    result = {}
    for name, source in cells():
        d = root / name
        d.mkdir(parents=True)
        src = d / "Main.scala"
        src.write_text(source)
        result[name] = [src]
    for name in NAMED:
        result[name] = [FIXTURES / (name + ".scala")]
    for name in MACROS:
        result[name] = [FIXTURES / "macros" / name / file for file in ("Macro.scala", "Main.scala")]
    for name, parents in ANCESTORS.items():
        d = root / name
        d.mkdir()
        src = d / "Main.scala"
        src.write_text('trait T1 { val m: Int = 1; println("t1=" + m) }\n'
                       'trait K extends T1 { override final val m = 4 }\n'
                       f'class C extends {parents}\n@main def run(): Unit = println((new C: T1).m)\n')
        result[name] = [src]
    result["Products"] = [FIXTURES / "products" / file for file in ("A.scala", "B.scala")]
    parentless = [FIXTURES / "parentless-products" / file for file in ("A.scala", "B.scala")]
    result["Parentless"] = result["ParentlessProducts"] = parentless
    for name in ("WatchBefore", "WatchAfter"):
        d = root / name
        d.mkdir()
        result[name] = []
        for file in ("A.scala", "B.scala", "Main.scala"):
            path = FIXTURES / "watch" / file
            src = d / file
            src.write_text(BEFORE if name == "WatchBefore" and path.name == "B.scala" else path.read_text())
            result[name].append(src)
    return result


def command(directory, stage, args, env=None):
    directory.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["timeout", "-v", "-k", "2", "90", *args], cwd=directory, capture_output=True, text=True, env=env)
    for suffix, data in (("out", proc.stdout), ("err", proc.stderr), ("exit", str(proc.returncode))):
        (directory / (stage + "." + suffix)).write_text(data)
    return proc


def abnormal(code, stderr=""):
    if code == 101:
        return "panic"
    if code == 124 or (code in (-9, 137) and "timeout: sending signal " in stderr):
        return "timeout"
    if code < 0 or 128 < code <= 192:
        return "signal"


# The oracle's own exceptions a named cell holds as its answer, by the exception's line: js.native on the JVM, and the
# JVM's AbstractMethodError where a class redeclares the member abstract above a trait's constant (Scala.js answers it).
ORACLE_THROWS = {"JSClass": 'Exception in thread "main" java.lang.Error: A method defined in a native JavaScript type',
                 "AbstractRedeclared": 'Exception in thread "main" java.lang.AbstractMethodError'}


def normal_paths(value, directory):
    # Recognise the working directory even when its name contains spaces.
    value = re.sub(re.escape(str(directory)) + r"""(?=/|$|[\s'"):,])""", "/$RUN", value)
    start = r"(?:file://)?(?:[A-Za-z]:[\\/]|/)"
    # Quotes, frames and diagnostic coordinates delimit paths containing spaces.
    value = re.sub(r"""(["'])""" + start + r"""[^:'"\n]+(?=(?::\d+)*\1)""", r"\1$PATH", value)
    value = re.sub(r"\(" + start + r"[^():\n]+(?=:\d+(?::\d+)?\))", "($PATH", value)
    value = re.sub(r"(?m)^([ \t]*)" + start + r"[^:\n]*?(?=:\d+(?::|$))", r"\1$PATH", value)
    return re.sub(r"(?<![\w./])" + start + r"""[^\s'"():,]*""", "$PATH", value)


def normal_stderr(value, directory):
    value = normal_paths(value, directory)
    # Stack coordinates move with the emitted code. The frame's method still matters.
    def frame(match):
        line = re.sub(r":\d+:\d+(?=[),\s]|$)", "", match[0])
        return re.sub(r"(\([^():\n]+):\d+\)", r"\1)", line)

    value = re.sub(r"(?m)^[ \t]*at [^\n]+", frame, value)
    return re.sub(r"(?m)^(\$PATH|\S+\.[cm]?js):\d+:\d+$", r"\1", value)


def stage_record(stage, proc, directory, diags=(), rendering=None):
    output = normal_paths(proc.stdout, directory) if rendering is None else rendering
    return stage, proc.returncode, diags, output, normal_stderr(proc.stderr, directory)


def diagnostics(directory):
    diags = []
    for raw in (directory / "diagnostics.jsonl").read_text().splitlines():
        diag = json.loads(raw)
        severity = diag["severity"]
        if severity == "outcome":
            continue
        if (severity not in ("error", "warning", "info") or not isinstance(diag["message"], str)
                or any(type(diag[k]) != int for k in ("line", "col") if k in diag)):
            raise ValueError(f"{directory}: malformed diagnostic {diag}")
        item = {k: diag[k] for k in ("severity", "message", "file", "line", "col") if k in diag}
        if item.get("file"):
            item["file"] = Path(item["file"]).name
        item["message"] = normal_paths(item["message"], directory)
        diags.append(item)
    return diags


def status(proc, directory, *, compiler=False, oracle=False, native_js=None, interpreter=False, stages=None):
    code = proc.returncode
    end = abnormal(code, proc.stderr)
    if code in (125, 126, 127) or (end and (not compiler or oracle)):
        raise ValueError(f"{directory}: command ended {code}\n{proc.stderr}")
    diags = []
    if compiler and not oracle and (not end or (directory / "diagnostics.jsonl").exists()):
        diags = diagnostics(directory)
    if stages is not None:
        stage = "interp" if interpreter else "build" if compiler else "run"
        stages.append(stage_record(stage, proc, directory, diags))
    if end:
        return end, str(code)
    if compiler:
        if oracle:
            diags = [{"severity": severity, "file": file, "line": line, "column": col, "message": list(msg)}
                     for severity, file, line, col, msg in scalac_diagnostics(proc.stderr)]
        if any(d["severity"] == "error" for d in diags):
            if code != 1:
                raise ValueError(f"{directory}: exit {code} with errors")
            return "refused", json.dumps(diags, sort_keys=True)
    if not code:
        return "ran", proc.stdout
    if oracle:
        # A named cell's own exception (ORACLE_THROWS) is an observed program exception.
        if native_js and code == 1 and native_js in proc.stderr:
            message = next(s for s in proc.stderr.splitlines() if s.startswith('Exception in thread "main"'))
            return "throws", json.dumps([code, proc.stdout, message])
    elif not compiler or (interpreter and proc.stderr.strip() and code == 3):
        message = proc.stderr.strip()
        if message.startswith('Exception in thread "main"'):
            message = message.splitlines()[0]
        return "throws", json.dumps([code, proc.stdout, message])
    raise ValueError(f"{directory}: exit {code} without a valid observation\n{proc.stderr}")


EXPORTS = {"OwnFields": ("public-m",), "Exported": ("answer", "own", "frozen")}


def exported(d, name, module, original, stages=None):
    if original[0] != "ran":
        return original
    script = ['import { make } from ' + json.dumps(module.as_uri()) + ';', 'const z = make();']
    if name == "OwnFields":
        script.append('console.log(JSON.stringify(Object.keys(z)));')
    else:
        script += ['console.log("answer=" + z.answer);', 'console.log("own=" + Object.hasOwn(z, "m"));',
                   'Object.freeze(Object.getPrototypeOf(z)); Object.freeze(z);', 'console.log("frozen=" + z.answer);']
    (d / "inspect.mjs").write_text("\n".join(script))
    proc = command(d, "export", ["node", "inspect.mjs"])
    if proc.returncode or not proc.stdout.startswith(original[1]):
        raise ValueError(f"{d}: export probe exit {proc.returncode}: {proc.stdout} {proc.stderr}")
    record = "ran", proc.stdout[len(original[1]):]
    if stages is not None:
        stages.append(stage_record("export", proc, d, rendering=export_lines(name, record)))
    return record


def export_lines(name, record):
    if record[0] != "ran":
        return dict.fromkeys(EXPORTS[name], record)
    if name == "OwnFields":
        keys = json.loads(record[1])
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            raise ValueError(f"{name}: invalid property enumeration: {keys}")
        return {"public-m": ("own property", str("m" in keys).lower())}
    lines = record[1].splitlines(keepends=True)
    if len(lines) != len(EXPORTS[name]):
        raise ValueError(f"{name}: malformed export probe: {lines}")
    return {label: ("ran", value) for label, value in zip(EXPORTS[name], lines)}


def oracle_run(root, name, files, leg, main):
    d = root / leg / name
    d.mkdir(parents=True)
    if leg == "scalajs":
        args = ["scala-cli", "--power", "run", "--js", "-S", "3.8.4", "--server=false", "--offline",
                "--jvm", "system", "--js-version", "1.22.0", "--js-no-opt", "-color:never",
                "--workspace", str(d / "work"), "--main-class", main, *files]
        if name in EXPORTS:
            (d / "linked").mkdir()
            args += ["--js-module-kind", "es", "--scratch-dir", str(d / "linked")]
        return status(command(d, "run", args), d, compiler=True, oracle=True)
    boot = Path.home() / ".sbt/boot/scala-3.8.4"
    sbt = sorted((boot / "org.scala-sbt/sbt").glob("*/"))
    if not sbt or not (boot / "lib/scala3-compiler_3-3.8.4.jar").is_file():
        raise ValueError(f"missing Scala 3.8.4 compiler in {boot}")
    cp = f"{boot}/lib/scala-library.jar:{boot}/lib/scala3-library_3-3.8.4.jar"
    if name in INTEROP:
        cp += ":" + os.environ["VAL_SCALAJS"]
    args = ["java", "-XX:-UsePerfData", "-XX:TieredStopAtLevel=1", "-XX:ActiveProcessorCount=2", "-cp", f"{boot}/lib/*:{sbt[0]}/*",
            "dotty.tools.dotc.Main", "-color:never", "-classpath", cp, "-d", ".", *files]
    built = status(command(d, "compile", args), d, compiler=True, oracle=True)
    if built[0] != "ran":
        return built
    return status(command(d, "run", ["java", "-XX:-UsePerfData", "-cp", f".:{cp}", main]), d, oracle=True, native_js=ORACLE_THROWS.get(name))


def oracle_batch(root, items, leg):
    # Isolate the unmodified programs' declarations while sharing compiler and linker startup.
    d = root / leg / "sources"
    d.mkdir(parents=True)
    files = []
    driver = ["object Matrix { def main(args: Array[String]): Unit = {"]
    for name, src in items:
        file = d / f"{name}.scala"
        file.write_text("package matrix." + name + "\n" + src)
        files.append(file)
        driver.append(f'println("cell:{name}"); matrix.{name}.run()')
    entry = d / "Matrix.scala"
    entry.write_text("\n".join([*driver, "} }"]))
    state, output = oracle_run(root, "generated", [*files, entry], leg, "Matrix")
    if state != "ran":
        raise ValueError(f"{leg}: generated matrix {state}: {output}")
    outputs = {}
    for line in output.splitlines(keepends=True):
        if line.startswith("cell:"):
            name = line.rstrip("\n")[5:]
            if name in outputs:
                raise ValueError(f"{leg}: duplicate cell {name}")
            outputs[name] = []
        elif not outputs:
            raise ValueError(f"{leg}: output outside a cell: {line}")
        else:
            outputs[name].append(line)
    check_names(outputs.keys(), (name for name, _ in items), leg)
    return {name: ("ran", "".join(lines)) for name, lines in outputs.items()}


def oracles(root, programs):
    generated = list(cells())
    jobs = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for leg in ORACLES:
            jobs.append((None, leg, pool.submit(oracle_batch, root, generated, leg)))
        for name in (*NAMED, *MACROS, *ANCESTORS, "Products", "Parentless", "ParentlessProducts", "WatchBefore", "WatchAfter"):
            main = ("boundary.main" if name == "Products" else "parentless.main" if name in ("Parentless", "ParentlessProducts")
                    else "session.main" if name.startswith("Watch")
                    else "run" if name in ANCESTORS else "main")
            for leg in ORACLES:
                jobs.append((name, leg, pool.submit(oracle_run, root, name, programs[name], leg, main)))
        results = {}
        for name, leg, future in jobs:
            result = future.result()
            if name is None:
                results.update({(name, leg): r for name, r in result.items()})
            else:
                results[name, leg] = result
    return results


def run_leg(root, name, files, leg, binary, stages, classpath=None):
    d = root / name / leg
    cp = os.environ["VAL_LIBRARY"]
    if name in INTEROP:
        cp += ":" + os.environ["VAL_SCALAJS"]
    args = [binary, "interp"] if leg == "interp" else [binary, "compiler", "build"]
    args += [*files, "--diagnostics", "diagnostics.jsonl"]
    if leg == "jvm":
        args += ["--target", "jvm"]
    if leg in ("js-sl", "jvm"):
        args.append("--std=scala-library")
    if classpath or leg in ("js-sl", "jvm") or name in INTEROP:
        args += ["--classpath", classpath or cp]
    if leg != "interp":
        args += ["-o", "x.jar" if leg == "jvm" else "x.js"]
    result = status(command(d, "build", args), d, compiler=True, interpreter=leg == "interp", stages=stages)
    if leg == "interp" or result[0] != "ran":
        return result
    args = ["java", "-XX:-UsePerfData", "-Xverify:all", "-cp", "x.jar:" + (classpath or cp), "TeqMain"] if leg == "jvm" else ["node", "x.js"]
    artifact = d / ("x.jar" if leg == "jvm" else "x.js")
    if not artifact.is_file():
        raise ValueError(f"{d}: build succeeded without {artifact.name}")
    return status(command(d, "run", args), d, stages=stages)


# A site includes its enclosing function, so another use of the same name cannot satisfy it.
READS = {
    "Invisible": {site: ("function " + site, "h", "m") for site in ("discarded", "untaken")},
    "Page": {"show": ("function show", "h", "name")},
    "Mix": {"parent": ("function main", "new C()", "m"), "ctor": ("class P", "this", "m")},
    "Both": {f: ("function " + f, "x", "m()") for f in ("a", "b")},
    **{name: {"parent": ("function run", "new C()", "m"), "ctor": ("class T1", "this", "m")}
       for name in ANCESTORS},
}
# Class registration can copy a trait descriptor. Inspect the registered prototype in the emitted scope.
# A getter is held to the constant its cell's program gives it (called on a bare object of its owner's prototype), not
# to its presence alone.
DESCRIPTORS = {
    "Invisible": [("X$M", "m", "get", "x")],
    "Page": [("X$M", "name", "get", "x"), ("Y", "name", "get", "y")],
    "Mix": [("K", "m", "get", 4), ("C", "m", "absent", None)],
    **{name: [(owner, "m", member, 4 if member == "get" else None) for owner in ("K", "C") for member in ("get", "set")]
       for name in ANCESTORS},
}
# The JavaScript legs whose emitted text the reads and descriptors are held on, each recorded apart.
TEXT_LEGS = {"js-lean": "js-text", "js-sl": "js-sl-text"}


def text_cells(d, name, js, stages=None):
    result = {}
    for label, (scope, receiver, member) in READS[name].items():
        body = re.search(r"^" + re.escape(scope) + r"\b[^\n]*\{(.*?)^\}", js, re.M | re.S)
        # Ignore initializer assignments and internal $-prefixed methods on this.
        reads = re.findall(re.escape(receiver) + r"\.([a-zA-Z_]\w*(?:\(\))?)(?![\w(]|\s*=)", body[1]) if body else []
        result[label] = "present" if reads == [member] else "missing"
    checks = {}
    for owner, field, member, value in DESCRIPTORS.get(name, []):
        desc = f"Object.getOwnPropertyDescriptor({owner}.prototype, {json.dumps(field)})"
        # Each check answers "present", "missing", or, for a getter that answers another value, "another constant".
        if member == "absent":
            expr = f'({desc} === undefined ? "present" : "missing")'
        elif member == "get":
            expr = (f'(typeof {desc}?.get !== "function" ? "missing" : '
                    f'Object.is({desc}.get.call(Object.create({owner}.prototype)), {json.dumps(value)}) ? "present" : "another constant")')
        else:
            expr = f'(typeof {desc}?.{member} === "function" ? "present" : "missing")'
        checks[f"{owner}.{field}.{member}"] = f'(typeof {owner} === "function" ? {expr} : "missing")'
    if checks:
        probe = "console.log(JSON.stringify([" + ", ".join(checks.values()) + "]));"
        entry = re.compile(r"^\$main\(\w+\);$", re.M)
        instrumented, n = entry.subn(lambda _: probe, js)
        if n != 1:
            raise ValueError(f"{name}: cannot locate emitted entry point")
        path = d / "descriptors.js"
        path.write_text(instrumented)
        proc = command(d, "descriptors", ["node", path])
        if proc.returncode:
            raise ValueError(f"{name}: descriptor probe exit {proc.returncode}: {proc.stderr}")
        values = json.loads(proc.stdout)
        if not isinstance(values, list) or len(values) != len(checks) or any(v not in ("present", "missing", "another constant") for v in values):
            raise ValueError(f"{name}: invalid descriptor probe: {values}")
        result.update(zip(checks, values))
        if stages is not None:
            stages.append(stage_record("descriptors", proc, d, rendering=values))
    return result


def bridge_record(disassembly):
    body = re.search(r"^public class C\b[^\n]*\n.*?^\{\n(.*?)^\}", disassembly, re.M | re.S)
    if not body:
        raise ValueError("javap output lacks class C")
    for method in re.split(r"(?=^  \S)", body[1], flags=re.M):
        if not re.match(r"  [^\n]*\bjava\.lang\.Object m\(\);\n", method):
            continue
        flags = re.search(r"^    flags: (.*)$", method, re.M)
        if not flags or "ACC_BRIDGE" not in flags[1]:
            return "bridge", "m(): Object lacks ACC_BRIDGE"
        calls = re.findall(r"^\s*\d+: (invoke\w+)\s+#\d+[^\n]*?// (.*)$", method, re.M)
        return "bridge", ", ".join(f"{op} {target}" for op, target in calls) or "no call"
    return "bridge", "absent"


def inspect_bridge(directory, classpath, stages=None):
    proc = command(directory, "javap", ["javap", "-c", "-v", "-classpath", classpath, "C"])
    if proc.returncode:
        raise ValueError(f"{directory}: javap exited {proc.returncode}: {proc.stderr}")
    record = bridge_record(proc.stdout)
    if stages is not None:
        stages.append(stage_record("javap", proc, directory, rendering=record))
    return record


def products(root, name, files, legs, binary, observations):
    up, down = files
    d = root / name / "upstream"
    cp = os.environ["VAL_LIBRARY"]
    upstream = []
    built = status(command(d, "build", [binary, "compiler", "build", up, "--target", "jvm", "--all-mains",
                                        "--products", "products", "--classpath", cp, "--diagnostics",
                                        "diagnostics.jsonl"]), d, compiler=True, stages=upstream)
    for leg in legs:
        observations[leg] = upstream.copy()
    if built[0] != "ran":
        return dict.fromkeys(legs, built)
    artifacts = d / "products"
    if not (artifacts / "teq-products.json").is_file():
        raise ValueError("upstream build wrote no products manifest")
    return {leg: run_leg(root, name, [down], leg, binary, observations[leg], str(artifacts) + ":" + cp) for leg in legs}


def modules(directory):
    return {path.relative_to(directory): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def watch_session(d, files, reverse, workers, binary, observations):
    d.mkdir(parents=True)
    for path in files:
        (d / path.name).write_bytes(path.read_bytes())
    files = [d / path.name for path in files]
    if reverse:
        files.reverse()
    env = dict(os.environ, TEQ_THREADS=str(workers))
    watched = d / "watched"
    args = [*files, "--module-per-file", "session"]
    results = {}
    snapshots = {}
    with (d / "watch.err").open("w") as err, subprocess.Popen(
        ["timeout", "-v", "-k", "2", "60", binary, "compiler", "watch", *args, "--split", watched],
        cwd=d, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True,
    ) as proc:
        try:
            for stage in ("Before", "After"):
                stages = observations[stage] = []
                if stage == "After":
                    changed = d / "B.scala"
                    changed.write_text((FIXTURES / "watch/B.scala").read_text())
                    proc.stdin.write(f"build\n{changed}\n\n")
                    proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    end = abnormal(proc.wait(timeout=5), (d / "watch.err").read_text())
                    if end:
                        results[stage] = (end, str(proc.returncode))
                        break
                    raise ValueError(f"{d}: watch ended without a reply ({proc.returncode})")
                (d / f"{stage}.json").write_text(line)
                reply = json.loads(line)
                if reply.get("ok") is not True:
                    raise ValueError(f"{d}: watch build failed: {reply}")
                stages.append(("reply", normal_paths(json.dumps(reply.get("warnings", [])), d),
                               normal_paths(json.dumps(reply.get("diagnostics", [])), d)))
                fresh = d / ("fresh" + stage)
                reference = status(command(d, "build" + stage, [binary, "compiler", "build", *args,
                                   "--split", fresh, "--diagnostics", "diagnostics.jsonl"], env), d, compiler=True, stages=stages)
                if reference[0] != "ran":
                    results[stage] = reference
                    break
                snapshots[stage] = modules(watched)
                if Path("main.mjs") not in snapshots[stage] or not (fresh / "main.mjs").is_file():
                    raise ValueError(f"{d}: missing module output")
                results[stage] = status(command(d, "run" + stage, ["node", watched / "main.mjs"]), d, stages=stages)
                fresh_run = status(command(d, "runFresh" + stage, ["node", fresh / "main.mjs"]), d, stages=stages)
                results[stage + ".stdout"] = fresh_run == results[stage]
                results[stage + ".bytes"] = snapshots[stage] == modules(fresh)
        finally:
            if proc.poll() is None:
                proc.stdin.write("quit\n")
                proc.stdin.flush()
            code = proc.wait(timeout=65)
    stderr = (d / "watch.err").read_text()
    for stages in observations.values():
        stages.append(("watch", code, normal_stderr(stderr, d)))
    if code:
        end = abnormal(code, stderr)
        if not end:
            raise ValueError(f"{d}: watch exited {code}")
        results["After"] = end, str(code)
    return results, snapshots


def check_option(option, targets, base, observed):
    check_names(observed.keys(), LEGS, option)
    for leg in LEGS:
        if leg in targets:
            proved = base[leg][0] != "panic" and observed[leg] == ("panic", "101")
        else:
            proved = observed[leg] == base[leg]
        if not proved:
            raise ValueError(f"{option}: option not proved on {leg}")


def prove_options(root, files, binary):
    def measure(d, teq):
        return {leg: run_leg(d, "sample", files, leg, teq, []) for leg in LEGS}
    base = measure(root / "base", binary)
    for option, (targets, condition) in proof_options(LEGS).items():
        wrapper = write_wrapper(root / option, binary, option, condition)
        check_option(option, targets, base, measure(wrapper.parent, wrapper))
        print(f"constant-val-reads proof: {option}: {', '.join(sorted(targets))} panic, other legs equal")


def oracle_records(expected, programs):
    result = {}
    for name, leg in product(programs, ORACLES):
        key = name, leg
        if key not in expected:
            raise ValueError(f"missing oracle record {key}")
        state, data = expected[key]
        if not isinstance(data, str) or state not in ("ran", "refused", "throws"):
            raise ValueError(f"{key}: malformed oracle record")
        if state == "refused":
            diags = json.loads(data)
            if not isinstance(diags, list) or not any(d["severity"] == "error" for d in diags) or not all(
                d["severity"] in ("error", "warning", "migration warning", "info") and isinstance(d["message"], list) and d["message"]
                and all(isinstance(s, str) for s in d["message"])
                and type(d["line"]) is int and type(d["column"]) is int for d in diags
            ):
                raise ValueError(f"{key}: malformed oracle refusal")
        if state == "throws":
            details = json.loads(data)
            if (key[1] != "scalac" or key[0] not in ORACLE_THROWS or len(details) != 3 or details[0] != 1
                    or not all(isinstance(s, str) for s in details[1:])):
                raise ValueError(f"{key}: malformed oracle exception")
        result[key] = state, data
    return result


def read_rows(name, oracle, observed, generated):
    if oracle[0] != "ran":
        state = verdict(oracle, observed) if oracle[0] == observed[0] == "refused" else None
        yield name, oracle, oracle if state == "as scalac" else observed
        return
    want = oracle[1].splitlines(keepends=True)
    got = observed[1].splitlines(keepends=True) if observed[0] == "ran" else []
    if generated:
        labels = ["ctor", "parent", "own", "pattern"]
        if len(want) != len(labels) or any(not s.startswith(label + " ") for label, s in zip(labels, want)):
            raise ValueError(f"{name}: malformed oracle lines: {want}")
    else:
        labels = [str(i + 1) for i in range(len(want))]
    if not want:
        yield name, oracle, observed
    for i, (label, line) in enumerate(zip(labels, want)):
        actual = observed
        if observed[0] == "ran":
            if i >= len(got):
                actual = "missing line", ""
            else:
                actual = "ran", "".join(got[i:]) if i + 1 == len(want) else got[i]
        yield name + "." + label, ("ran", line), actual


def digest(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()[:16]


def bound(actual, references, stages):
    return actual[0], f"{actual[1]}\t[teq {digest(stages)}]\t[oracles {digest(references)}]"


def pending_binding(record):
    # The first difference is for the reader. Only the kind and the two bindings are compared.
    return record[0], record[1].rsplit("\t", 2)[-2:]


def references(cell, records):
    name, _, label = cell.partition(".")
    refs = [records[name, side] for side in ORACLES]
    if label in EXPORTS.get(name, ()):
        refs.append(records[name + ".export", "scalajs"])
    if label == "bridge":
        refs.append(records[cell, "scalac"])
    return refs


def validate_pending(expected, pending):
    # An update that removes a repaired line must still verify its original oracle binding.
    for key, (reason, kind, value) in pending.items():
        if (key not in expected or key[1] in ORACLES or not reason or not isinstance(value, str)
                or kind not in ("ran", "refused", "throws", "missing line", "panic", "timeout", "signal",
                                "text", "bytes", "output", "own property", "bridge")):
            raise ValueError(f"{key}: malformed pending entry")
        if not re.search(r"\t\[teq [0-9a-f]{16}\]\t\[oracles " + digest(references(key[0], expected)) + r"\]\Z", value):
            raise ValueError(f"{key}: pending entry bound to different oracles")


# The cells whose right answer is Scala.js's on every leg: scalac compiles the program without a diagnostic and its class
# files throw where the language gives the constant (a class redeclaring the member abstract above a trait's constant).
RIGHT_FROM_SCALAJS = {"AbstractRedeclared": "scalac's class files throw AbstractMethodError; the right answer is 4"}


# The cells of a Float constant read by a parent's constructor (the revert's review, 2 Dec): the slot made before the
# constructors run holds a Double, in the interpreter and in a macro's evaluation, which bakes it into every target.
FLOAT_SLOT = {"FloatConstructor", "FloatConstructorMacro"}


def reason(name, label, leg, want, actual):
    if name in RIGHT_FROM_SCALAJS and leg == "jvm":
        return RIGHT_FROM_SCALAJS[name]
    if name in FLOAT_SLOT and actual[0] == "ran":
        return (("a read inside a macro, at compile time: " if name in MACROS else "")
                + "a Float constant's slot holds a Double before the constructors run"
                + " (P2, the constant accessor and its literal from the typed constant's value)")
    if name in MACROS and actual[0] == "ran":
        part = "P3, the overriding relation" if name == "MacroOverloadCall" else "P2, the field-less getter an ordinary member"
        return ("the same read at run time" if RUN_TIME_LINE.get(name) == label else "a read inside a macro, at compile time") + f" ({part})"
    if name == "ProductReaders" and actual[0] == "ran":
        return "a case class's reader takes the constructor's field, not the overriding constant (" + (
            "the JVM's case-class readers, native's part)" if leg == "jvm" else "P2, the field-less getter an ordinary member)")
    if actual[0] == "refused":
        return "different refusal diagnostic" if want[0] == "refused" else "compiler refusal"
    if name == "JSClass" and leg == "interp" and actual[0] == "throws":
        return "interpreter cannot execute JavaScript interop"
    if actual[0] != "ran":
        return actual[0]
    if name in ("Both", "Dispatch") or "_widened_" in name or "_nonconstant_" in name:
        return "constructor read before field initialization"
    if leg == "interp" and (name == "Mix" or name == "Concrete" and label in ("7", "9")):
        return "interpreter selects the trait constant over the class getter (the forwarder part: scalac answers by the class chain)"
    if (name == "Columns" and label == "5") or (name == "Concrete" and label in ("4", "5", "7")):
        return "constructor read before field initialization"
    if leg == "interp" and ("_concrete_val_" in name or name in ("Columns", "Concrete", *ANCESTORS)):
        return "constructor reads the concrete parent slot (P2, the field-less getter an ordinary member)"
    if name.startswith("Parentless"):
        return "parentless constant read (P2, the field-less getter an ordinary member)"
    if want[0] != "ran":
        return "accepted where oracle " + want[0]
    return "a read through the parent's member misses the field-less constant (P2, the field-less getter an ordinary member)"


def recorded(root, recording, expected, skipped):
    binary = os.environ["VAL_TEQ"]
    generated = dict(cells())
    programs = sources(root / "src")
    prove_options(root / "proof", programs["Invisible"], binary)
    refs = oracles(root / "oracles", programs) if recording else expected
    refs = oracle_records(refs, programs)
    for (name, leg), ref in refs.items():
        yield name, leg, ref, ref, ""
        if leg == "scalajs" and ref != refs[name, "scalac"]:
            print(f"constant-val-reads oracle disagreement: {name}: scalac {refs[name, 'scalac']!r}, Scala.js {ref!r}")

    export_refs = {}
    for name in EXPORTS:
        key = name + ".export", "scalajs"
        if recording:
            d = root / "oracles" / "scalajs" / name
            module, = (d / "linked").glob("*.mjs")
            export_refs[name] = exported(d, name, module, refs[name, "scalajs"])
        else:
            export_refs[name] = expected[key]
        refs[key] = export_refs[name]
        yield key[0], key[1], export_refs[name], export_refs[name], ""

    for name in DISPATCH:
        key = name + ".bridge", "scalac"
        ref = inspect_bridge(root / "oracles" / "scalac" / name, ".") if recording else expected[key]
        refs[key] = ref
        yield key[0], key[1], ref, ref, ""

    counts = Counter()

    def row(cell, leg, want, actual, why, stages):
        if not recording and expected.get((cell, leg)) != want:
            raise ValueError(f"{cell} {leg}: missing or inconsistent oracle record")
        matches = want == actual
        counts[leg, "as oracle" if matches else why] += 1
        return cell, leg, want, want if matches else bound(actual, references(cell, refs), stages), why

    def runtime(name, leg, result, stages, variant=None):
        ref = refs[name, "scalajs" if leg.startswith("js-") or name in RIGHT_FROM_SCALAJS else "scalac"]
        for cell, want, actual in read_rows(name, ref, result, name in generated):
            why = reason(name, cell.rpartition(".")[2], leg, want, actual)
            yield row(cell, variant or leg, want, actual, why, stages)

    ordinary = [n for n in programs if n not in ("Products", "ParentlessProducts", "WatchBefore", "WatchAfter")]
    d = root / "runs"

    def measure(name):
        stages = {leg: [] for leg in LEGS}
        return {leg: run_leg(d, name, programs[name], leg, binary, stages[leg]) for leg in LEGS}, stages
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, (results, stages) in zip(ordinary, pool.map(measure, ordinary)):
            for leg in LEGS:
                yield from runtime(name, leg, results[leg], stages[leg])
            if name in DISPATCH:
                cell = name + ".bridge"
                actual = results["jvm"]
                observation = stages["jvm"].copy()
                if actual[0] == "ran":
                    actual = inspect_bridge(d / name / "jvm", "x.jar", observation)
                yield row(cell, "jvm", refs[cell, "scalac"], actual, "JVM bridge", observation)
            if name in EXPORTS:
                for leg in ("js-lean", "js-sl"):
                    directory = d / name / leg
                    observation = stages[leg].copy()
                    got = exported(directory, name, directory / "x.js", results[leg], observation)
                    values = export_lines(name, got)
                    for label, want in export_lines(name, export_refs[name]).items():
                        why = "own property representation (P2, the field-less getter an ordinary member)" if name == "OwnFields" else "export reads the constant property (P2, the field-less getter an ordinary member)"
                        yield row(name + "." + label, leg, want, values[label], why, observation)
            if name in READS:
                labels = [*READS[name], *(".".join(rule[:3]) for rule in DESCRIPTORS.get(name, []))]
                for leg, text_leg in TEXT_LEGS.items():
                    out_dir = d / name / leg
                    result = results[leg]
                    observation = stages[leg].copy()
                    if result[0] == "ran":
                        checks = text_cells(out_dir, name, (out_dir / "x.js").read_text(), observation)
                        check_names(checks.keys(), labels, name)
                        observation.append(checks)
                    for label in labels:
                        actual = ("text", checks[label]) if result[0] == "ran" else result
                        why = "emitted reader (P2, the field-less getter an ordinary member)" if label in READS[name] else "prototype descriptor (P2, the field-less getter an ordinary member)"
                        yield row(name + "." + label, text_leg, ("text", "present"), actual, why, observation)
    for name, legs in (("Products", ("js-lean",)), ("ParentlessProducts", LEGS)):
        stages = {}
        for leg, observed in products(d, name, programs[name], legs, binary, stages).items():
            yield from runtime(name, leg, observed, stages[leg])
    baseline = {}
    for workers, reverse in product((1, 8), (False, True)):
        variant = f"js-watch-{workers}-" + ("reverse" if reverse else "forward")
        observations = {}
        states, trees = watch_session(d / variant, programs["WatchBefore"], reverse, workers, binary, observations)
        for stage in ("Before", "After"):
            stages = observations.get(stage, observations["Before"])
            name = "Watch" + stage
            result = states.get(stage, states["Before"])
            yield from runtime(name, "js-lean", result, stages, variant)
            if stage in trees:
                baseline.setdefault(stage, trees[stage])
                equal = states[stage + ".bytes"] and baseline[stage] == trees[stage]
                actual = "bytes", "equal" if equal else "different"
                stdout = "output", "equal" if states[stage + ".stdout"] else "different"
            else:
                actual = stdout = result
            yield row(name + ".fresh-output", variant, ("output", "equal"), stdout, "fresh and watched output", [*stages, stdout])
            yield row(name + ".modules", variant, ("bytes", "equal"), actual, "module bytes", [*stages, actual])
    for (leg, kind), count in sorted(counts.items()):
        print(f"constant-val-reads {leg}: {count} {kind}")


def observation_plants(root, passed):
    binary = os.environ["VAL_TEQ"]
    commands = {"teq": binary, "node": shutil.which("node"), "java": shutil.which("java")}

    source = root / "Sample.scala"
    root.mkdir()
    source.write_text("""object Sample {
  def main(args: Array[String]): Unit = {
    if (args.length != 0) throw new RuntimeException("sample")
    println("ok")
    println("also ok")
  }
}
""")
    oracle = "ran", "ok\nalso ok\n"

    def measure(directory, leg, changes):
        wrappers = directory / "bin"
        wrappers.mkdir(parents=True)
        for tool, change in changes.items():
            wrapper = wrappers / tool
            args = "sys.argv[1:] + ['throw']" if tool == "java" else "sys.argv[1:]"
            wrapper.write_text("#!/usr/bin/env python3\n"
                               "import json, os, re, subprocess, sys\n"
                               f"p = subprocess.run([{commands[tool]!r}] + {args}, capture_output=True)\n"
                               "out, err, code = p.stdout, p.stderr, p.returncode\n"
                               + change + "\nsys.stdout.buffer.write(out)\nsys.stderr.buffer.write(err)\nsys.exit(code)\n")
            wrapper.chmod(0o755)
        stages = []
        with patch.dict(os.environ, PATH=str(wrappers) + os.pathsep + os.environ["PATH"]):
            result = run_leg(directory, "sample", [source], leg, wrappers / "teq" if "teq" in changes else binary, stages)
        for cell, want, actual in read_rows("sample", oracle, result, False):
            if want != actual:
                return (cell, leg), want, bound(actual, oracle, stages)
        raise ValueError(f"sample {leg}: plant needs a listed difference")

    wrong = 'out = out.replace(b"ok", b"wrong", 1)'
    path = 'err += (os.getcwd() + "/entry.js:13:7\\n").encode()'
    node = wrong + "\n" + path
    warning = {"severity": "warning", "file": "Sample.scala", "line": 2, "col": 4, "message": "sample warning"}
    add_warning = f'with open("diagnostics.jsonl", "a") as f: print(json.dumps({warning!r}), file=f)'
    frame = 'assert b"Sample$.main(Sample.scala:" in err'
    for leg, control, plants in [
        ("js-lean", {"node": node}, [
            ("run-stderr", {"node": node + '\nerr += b"additional message"'}, True),
            ("build-warning", {"teq": add_warning}, True),
            ("build-stderr", {"teq": 'err += b"build message"'}, True),
            ("build-stdout", {"teq": 'out += b"build message"'}, True),
            ("sibling-stdout", {"node": node + '\nout += b"extra line\\n"'}, True),
            ("run-directory", {}, False),
            ("node-position", {"node": node.replace(":13:7", ":97:41")}, False),
            ("external-path", {"node": node.replace("os.getcwd()", '"/another directory"')}, False),
        ]),
        ("jvm", {"java": frame}, [
            ("jvm-second-line", {"java": frame + '\nerr = err.replace(b"$.main(", b"$.other(", 1)'}, True),
            ("stage-exit", {"java": frame + "\ncode += 1"}, True),
            ("jvm-frame-line", {"java": frame + '\nerr = re.sub(rb"(\\.scala:)\\d+\\)", rb"\\g<1>987)", err)'}, False),
        ]),
        ("interp", {"teq": wrong}, [
            ("interp-stderr", {"teq": wrong + '\nerr += b"interpreter message"'}, True),
        ]),
    ]:
        key, want, baseline = measure(root / leg / "original", leg, control)
        listed = {key: ("sample difference", *baseline)}
        for label, changes, red in plants:
            found, answer, observed = measure(root / leg / label, leg, control | changes)
            errors, _ = differences({key: want}, listed, {found: observed}, binding=pending_binding)
            if answer != want or errors != ([(key, "changed difference")] if red else []):
                raise ValueError(f"selftest missed {label}: {errors}")
            passed(label, "changed difference" if red else "stayed green")


def selftest(root):
    counts = Counter()

    def passed(label, result):
        counts[label] += 1
        print(f"constant-val-reads selftest: {label}: {result}")

    def rejected(label, fn):
        try:
            fn()
        except (ValueError, OSError):
            passed(label, "rejected")
        else:
            raise ValueError(f"selftest missed {label}")

    key = ("sample", "jvm")
    oracle = ("ran", "ok\n")
    expected = {key: oracle}
    path = root / "records.tsv"
    save(path, ("status", "output"), expected)
    record = path.read_text()
    for label, data in [("missing record", ""), ("duplicate record", record + record),
                        ("malformed record", "sample\tjvm\tran\n"),
                        ("unknown cell", record.replace("sample", "other"))]:
        path.write_text(data)
        rejected(label, lambda: check_names(load(path, 2).keys(), expected.keys(), label))

    save(path, (ORACLE_HEADER, "output"), expected)
    load(path, 2, ORACLE_HEADER)
    path.write_text(path.read_text().replace(ORACLE_HEADER, "oracle status"))
    rejected("oracle-version", lambda: load(path, 2, ORACLE_HEADER))

    def problem(actual, pending, ref=oracle):
        issues, _ = differences({key: ref}, pending, {key: actual}, binding=pending_binding)
        return [why for _, why in issues]

    diag = {"severity": "error", "file": "Main.scala", "line": 1, "col": 4, "message": "test error"}
    (root / "diagnostics.jsonl").write_text(json.dumps(diag) + "\n")
    def process(code):
        return subprocess.CompletedProcess([], code, "", "-- [E007] Type Mismatch Error: Main.scala:1:3 ----\n1 |foo\n  |   ^\n  |test error\n")
    for code, kind in [(101, "panic"), (-9, "signal"), (124, "timeout")]:
        rejected("oracle " + kind, lambda: status(process(code), root, compiler=True, oracle=True))
        stages = []
        actual = status(process(code), root, compiler=True, stages=stages)
        listed = {key: (kind, *bound(actual, oracle, stages))}
        if (actual[0] != kind or problem(bound(actual, oracle, stages), {}) != ["unlisted difference"]
                or problem(bound(actual, oracle, stages), listed) or problem(oracle, listed) != ["now matches scalac"]):
            raise ValueError(f"selftest missed compiler {kind}")
        other = ("ran", "changed\n")
        if problem(bound(actual, other, stages), listed, other) != ["changed difference"]:
            raise ValueError("selftest missed changed oracle")
        passed("compiler " + kind, "rejected unless listed against this oracle")
    for code in (137, -9):
        if abnormal(code, "timeout: sending signal KILL") != "timeout" or abnormal(code) != "signal":
            raise ValueError("selftest: forced timeout and SIGKILL conflated")
    passed("forced timeout", "distinguished from SIGKILL")
    refs = expected | {("sample", leg): oracle for leg in ORACLES}
    listed = {key: ("sample difference", *bound(("ran", "old"), references("sample", refs), []))}
    validate_pending(refs, listed)
    rejected("changed oracle for a repaired pending line",
             lambda: validate_pending(refs | {("sample", "scalajs"): ("ran", "different")}, listed))
    rejected("harness failure", lambda: status(process(127), root, compiler=True))
    rejected("oracle runtime failure", lambda: status(process(1), root, oracle=True))
    rejected("refusal diagnostic with success status", lambda: status(process(0), root, compiler=True))
    refused = status(process(1), root, compiler=True, oracle=True)
    actual = status(process(1), root, compiler=True)
    if refused[0] != "refused" or verdict(refused, actual) != "as scalac":
        raise ValueError(f"selftest: matching refusals differ: {refused}, {actual}")
    for field, value in [("message", "different"), ("col", 5)]:
        if verdict(refused, ("refused", json.dumps([diag | {field: value}]))) != "wrong refusal":
            raise ValueError(f"selftest missed changed {field}")
        passed("wrong refusal " + field, "rejected")
    (root / "diagnostics.jsonl").write_text("")
    rejected("refusal exit without diagnostic", lambda: status(process(1), root, compiler=True))
    targets = {"jvm", "js-sl"}
    base = dict.fromkeys(LEGS, oracle)
    wrapped = base | dict.fromkeys(targets, ("panic", "101"))
    check_option("shared option", targets, base, wrapped)
    for label, bad in [("dropped option", wrapped | {"js-sl": oracle}),
                       ("leaked option", wrapped | {"js-lean": ("panic", "101")}),
                       ("missing proof result", {k: v for k, v in wrapped.items() if k != "interp"})]:
        rejected(label, lambda: check_option(label, targets, base, bad))

    declaration = """  public java.lang.Object m();
    descriptor: ()Ljava/lang/Object;
    flags: (0x1041) ACC_PUBLIC, ACC_BRIDGE, ACC_SYNTHETIC
    Code:
         0: aload_0
         1: invokevirtual #22                 // Method m:()Ljava/lang/String;
         4: areturn
"""
    listing = "public class C extends P implements K\n{\n" + declaration + "}\n"
    ref = bridge_record(listing)
    if ref != ("bridge", "invokevirtual Method m:()Ljava/lang/String;"):
        raise ValueError("selftest: bridge control failed")
    for label, plant in (("missing bridge", listing.replace(declaration, "")),
                         ("different bridge target", listing.replace("// Method m:", "// Method P.m:"))):
        if problem(bridge_record(plant), {}, ref) != ["unlisted difference"]:
            raise ValueError(f"selftest missed {label}")
        passed(label, "rejected")

    js = '''class X$M { get m() { return "x"; } }
function discarded(h) {
  h.m;
}
function untaken(h, take) {
  if (take) return println$Any(h.m);
}
function a(x) {
  return x.m();
}
function b(x) {
  return x.m();
}
function main() {
  const x = new X$M(); discarded(x); untaken(x, false); console.log("ok");
}
function $main(f) { f(); }
$main(main);
'''
    for label, name, old, new, failed in [
        ("stale property read", "Both", "return x.m();", "return x.m;", "a"),
        ("untaken property changed to call", "Invisible", "println$Any(h.m)", "println$Any(h.m())", "untaken"),
        ("missing accessor", "Invisible", 'get m() { return "x"; }', "", "X$M.m.get"),
        ("getter returning another literal", "Invisible", 'get m() { return "x"; }', 'get m() { return "WRONG"; }', "X$M.m.get"),
    ]:
        original = text_cells(root, name, js)
        planted = js.replace(old, new, 1)
        checks = text_cells(root, name, planted)
        if (any(v != "present" for v in original.values()) or {k for k, v in checks.items() if v != "present"} != {failed}):
            raise ValueError(f"selftest missed {label}: {checks}")
        outputs = []
        for program in (js, planted):
            (root / "sample.js").write_text(program)
            proc = command(root, "run", ["node", "sample.js"])
            outputs.append((proc.returncode, proc.stdout))
        if outputs != [(0, "ok\n")] * 2:
            raise ValueError(f"selftest changed stdout: {outputs}")
        passed(label, "rejected, stdout unchanged")
    # The review's first plant: a reader changed in the scala-library leg's output alone. Each JavaScript leg's text is
    # held apart, so the lean text passing does not hide the other's.
    if set(TEXT_LEGS) != {"js-lean", "js-sl"}:
        raise ValueError(f"selftest: emitted text not held on both JavaScript legs: {TEXT_LEGS}")
    lean, library = text_cells(root, "Invisible", js), text_cells(root, "Invisible", js.replace("  h.m;", "  h.m();", 1))
    if any(v != "present" for v in lean.values()) or {k for k, v in library.items() if v != "present"} != {"discarded"}:
        raise ValueError(f"selftest missed a scala-library reader changed alone: {lean} {library}")
    passed("scala-library text alone", "rejected")
    # A getter answering another value is told from no getter: "another constant" and "missing".
    wrong = text_cells(root, "Invisible", js.replace('get m() { return "x"; }', 'get m() { return "WRONG"; }', 1))
    gone = text_cells(root, "Invisible", js.replace('get m() { return "x"; }', "", 1))
    if wrong.get("X$M.m.get") != "another constant" or gone.get("X$M.m.get") != "missing":
        raise ValueError(f"selftest: another constant not told from a missing getter: {wrong} {gone}")
    passed("getter result", "another constant distinguished from a missing getter")
    observation_plants(root / "observations", passed)
    print("constant-val-reads selftest:", ", ".join(f"{kind}={n}" for kind, n in counts.items()))
