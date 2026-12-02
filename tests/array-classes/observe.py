"""Build one shape in batches, then measure each accepted entry in a fresh JVM."""
from functools import lru_cache
from pathlib import Path
import sys
import os
import re
import shutil
import subprocess
from time import monotonic


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))
from compiler_failure import LIMITS, CompilerFailure, command, failure_kind
from program_observation import jvm
from refusals import check_success, diagnose
from transcript import build_diagnostics, observed, payload, stage


SCALA = "3.8.4"
BUILT = "built"
LAUNCH = """public class Launch {
  public static void main(String[] args) throws Throwable {
    Class<?> c = Class.forName("arrmap." + args[0] + "$");
    try { c.getMethod("entry").invoke(c.getField("MODULE$").get(null)); }
    catch (java.lang.reflect.InvocationTargetException ex) { throw ex.getCause(); }
  }
}

class ListUses {
  public static void main(String[] args) throws Exception {
    var javap = java.util.spi.ToolProvider.findFirst("javap").orElseThrow();
    try (var listing = new java.io.PrintWriter("marked.txt", java.nio.charset.StandardCharsets.UTF_8)) {
      int status = javap.run(listing, new java.io.PrintWriter(System.err, true), args);
      listing.flush();
      if (listing.checkError()) throw new java.io.IOException("cannot write marked.txt");
      if (status != 0) System.exit(status);
    }
  }
}
"""


@lru_cache(maxsize=256)
def marked_use(block, consumer):
    focus = re.search(r"^  public [^\n]* focus\([^\n]*\);\n    descriptor: (\S+)\n", block, re.M)
    if not focus:
        raise ValueError("missing focus descriptor")
    code = re.split(r"^  (?:public|private|protected) ", block[focus.end():], maxsplit=1, flags=re.M)[0]
    selected = []
    previous = ""
    for op, operand in re.findall(r"^\s*\d+:\s+(\w+)[ \t]*(.*)$", code, re.M):
        ref = operand.partition("//")[2].strip().split(" ")[-1]
        if op == "instanceof" or (op == "checkcast" and consumer == "type test"):
            selected.append(f"{op} {ref}")
        elif re.fullmatch(r"[ailfdcbs]aload|arraylength", op):
            selected.append(op)
        elif op.startswith("invoke"):
            if consumer == "type test" and ".isArray:" in ref:
                selected.append(f"{op} {ref} rank={previous}")
            elif (re.search(r"(?:IArray\$|ArrayOps\$|Array\$|Arrays|ScalaRunTime\$?|jvm\$package\$)\."
                            r"(?:apply|length|head|map|toString|isArray|array_\w+|linkedArray\w+)"
                            r"(?:\$extension)?:", ref)
                  or re.search(r"Predef\$\.\w+ArrayOps:", ref)
                  or (consumer == "Arrays.toString" and ("toString:" in ref or "arraysToString" in ref))):
                selected.append(f"{op} {ref}")
        if operand.startswith("#") and "//" in operand:
            operand = re.sub(r"^#\d+\s*", "", operand)
            if op == "ldc_w":
                op = "ldc"
        previous = (op + " " + operand).strip()
    return focus[1], " + ".join(selected)


@lru_cache(maxsize=1024)
def marked_call(block):
    """The reference by which a program calls its consumer: the declaration's descriptor as the call site names it."""
    method = re.search(r"^  public [^\n]* program\([^\n]*\);\n", block, re.M)
    if not method:
        raise ValueError("missing program method")
    code = re.split(r"^  (?:public|private|protected) ", block[method.end():], maxsplit=1, flags=re.M)[0]
    calls = [f"{op} {ref}" for op, ref in
             re.findall(r"^\s*\d+:\s+(invoke\w+)[^\n]*//\s*\w+ (arrmap/C\d+\$?\.focus:\S+)$", code, re.M)]
    if len(calls) != 1:
        raise ValueError(f"expected one call of the consumer, found {calls}")
    return calls[0]


def refusal(error):
    return {"build": error, "status": 1, "class": None, "descriptor": None, "call": None, "operation": None,
            "output": ""}


def observation(code, output, cell, listing, caller, stderr=""):
    if code < 0 or any(s in stderr for s in ("ClassNotFoundException: arrmap.", "NoSuchMethodException: arrmap.P",
                                             "Could not find or load main class Launch")):
        raise ValueError(f"JVM could not run entry (exit {code}): {stderr}")
    desc, op = marked_use(listing, cell.consumer)
    lines = output.splitlines(keepends=True)
    classes = [line for line in lines if line.startswith("class=")]
    if len(classes) > 1 or (code == 0 and cell.kind == "array" and len(classes) != 1):
        raise ValueError(f"expected one observed array class: {output}")
    if classes:
        lines.remove(classes[0])
    # The exception message is observable. Stack frames contain the JDK's own line numbers.
    if code:
        stderr = "".join(line for line in stderr.splitlines(keepends=True) if not line.startswith("\tat "))
    return {"build": BUILT, "status": code, "class": classes[0][6:].rstrip("\n") if classes else None,
            "descriptor": desc, "call": marked_call(caller), "operation": op, "output": "".join(lines) + stderr}


def scalac_command(workspace, library, dest):
    return jvm("scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--offline", "-q", "--jvm", "system",
               "--workspace", workspace, "--classpath", library, "-d", dest)


SLOWEST = {"build": 0.0, "cell": 0.0}
# The launcher's class files by the javac that compiled them: one compilation serves a process's batches.
LAUNCHER = {}


def timed(kind, start):
    SLOWEST[kind] = max(SLOWEST[kind], monotonic() - start)


def checked(args):
    rc, output = command(args, 90)
    if rc:
        raise ValueError(f"{args[0]} exit {rc}: {output}")
    return output


def sources_of(name, cell):
    return {"Common.scala", cell.maker_id + ".scala", cell.use_id + ".scala", name + ".scala"}


def measure(root, sources, cells, scalac, binary, library, cell_times, *, complete=False, neighbours=()):
    """`neighbours`: names of `sources` built beside the pieces and entries in every build, no cell's (the batch
    check's plant)."""
    stages = []
    try:
        rows = measure_batch(root, sources, cells, scalac, binary, library, cell_times, stages, neighbours)
    except CompilerFailure as failure:
        if len(cells) == 1:
            rows = {key: observed(refusal(failure.kind), stages, sources_of(key, cell), root, abnormal=True)
                    for key, cell in cells.items()}
        else:
            # Each program needs Common, its maker and its consumer. Attribute a
            # batch failure only if an individual program reproduces that failure.
            entries = list(cells.items())
            middle = len(entries) // 2
            rows = {}
            for i, part in enumerate((entries[:middle], entries[middle:])):
                directory = root / str(i)
                directory.mkdir()
                rows.update(measure(directory, sources, dict(part), scalac, binary, library, cell_times, complete=True,
                                    neighbours=neighbours))
            if not any(row["build"] == failure.kind for row in rows.values()):
                raise ValueError(f"compiler failure in batch only: {failure}") from failure
    return rows if complete else {key: payload(row) for key, row in rows.items()}


def measure_batch(root, sources, cells, scalac, binary, library, cell_times, stages=None, neighbours=()):
    if stages is None:
        stages = []

    def checked_stage(name, args):
        result, output, _ = stage(name, args, 90, root)
        stages.append(result)
        if result["exit"] or result["timed_out"]:
            raise ValueError(f"{name} exit {result['exit']}: {output}")
        return output

    src = root / "src"
    src.mkdir()
    for name, content in sources.items():
        (src / (name + ".scala")).write_text(content)
    javac = shutil.which("javac")
    if javac not in LAUNCHER:
        (root / "Launch.java").write_text(LAUNCH)
        checked_stage("launcher", jvm("javac", "-d", root, root / "Launch.java"))
        LAUNCHER[javac] = {path.name: path.read_bytes() for path in root.glob("*.class")}
    for name, content in LAUNCHER[javac].items():
        (root / name).write_bytes(content)

    pieces = sorted({n for cell in cells.values() for n in (cell.maker_id, cell.use_id)})
    rejected = {}
    step = 0

    def compile_until_clean(with_entries):
        nonlocal step
        while True:
            names = [n for n in pieces if n not in rejected]
            if with_entries:
                names += [n for n, c in cells.items()
                          if not any(k in rejected for k in (c.maker_id, c.use_id, n))]
            step += 1
            dest = root / f"classes{step}"
            dest.mkdir()
            diagnostics = None if scalac else root / f"diagnostics{step}.jsonl"
            if scalac:
                args = scalac_command(root / "ws", library, dest)
            else:
                args = [binary, "compiler", "build", "--target", "jvm", "--classpath", library, "--products", dest,
                        "--diagnostics", diagnostics]
            start = monotonic()
            result, out, _ = stage("entries" if with_entries else "pieces",
                                [*args, src / "Common.scala", *(src / (n + ".scala") for n in (*neighbours, *names))],
                                LIMITS["build"], root)
            timed("build", start)
            stages.append(result)
            rc = result["exit"]
            failure = "timed out" if result["timed_out"] else failure_kind(rc, out)
            if scalac or diagnostics.exists() or (not failure and rc in (0, 1)):
                result["diagnostics"] = build_diagnostics(out, diagnostics, root)
            if failure:
                raise CompilerFailure(failure, out)
            if rc not in (0, 1):
                raise ValueError(f"compiler exit {rc}: {out}")
            if rc == 0:
                check_success(out, diagnostics)
                return dest
            rejected.update(diagnose(out, src, names, diagnostics))

    compile_until_clean(False)
    dest = compile_until_clean(True)
    builds = stages.copy()
    uses = sorted({cell.use_id for cell in cells.values()} - rejected.keys())
    uses += sorted(n for n, cell in cells.items() if not rejected.keys() & {cell.maker_id, cell.use_id, n})
    listings = {}
    if uses:
        checked_stage("marked use", jvm("java", "-cp", root, "ListUses", "-c", "-s", "-p", "-classpath", dest,
                                        *("arrmap." + n + "$" for n in uses)))
        text = (root / "marked.txt").read_text()
        for block in re.split(r"^Compiled from ", text, flags=re.M)[1:]:
            name = re.match(r'"(C\d+|P\d+_\d+)\.scala"', block)
            if not name or name[1] in listings:
                raise ValueError("unexpected javap listing: " + block[:100])
            listings[name[1]] = block
        if listings.keys() != set(uses):
            raise ValueError("missing javap listing: " + str(set(uses) - listings.keys()))

    def run(entry):
        n, cell = entry
        # An invalid maker prevents construction before its value can reach the consumer.
        for component in (cell.maker_id, cell.use_id, n):
            if component in rejected:
                return n, observed(refusal(rejected[component]), builds, sources_of(n, cell), root)
        cp = os.pathsep.join(map(str, (dest, library, root)))
        start = monotonic()
        args = jvm("java", "-XX:TieredStopAtLevel=1", "-cp", cp, "Launch", n)
        vm, _, stderr = stage("program", args, LIMITS["cell"], root)
        if vm["timed_out"]:
            raise subprocess.TimeoutExpired(args, LIMITS["cell"])
        cell_times[n] = monotonic() - start
        timed("cell", start)
        row = observation(vm["exit"], vm["stdout"], cell, listings[cell.use_id], listings[n], stderr)
        return n, observed(row, [*builds, vm], sources_of(n, cell), root)

    return dict(map(run, cells.items()))
