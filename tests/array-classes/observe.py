"""Build one shape in batches, then measure each accepted entry in a fresh JVM."""
from functools import lru_cache
import os
import re
import subprocess
from time import monotonic


SCALA = "3.8.4"
BUILT = "built"
LAUNCH = """public class Launch {
  public static void main(String[] args) throws Throwable {
    Class<?> c = Class.forName("arrmap." + args[0] + "$");
    try { c.getMethod("entry").invoke(c.getField("MODULE$").get(null)); }
    catch (java.lang.reflect.InvocationTargetException ex) { throw ex.getCause(); }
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
        previous = (op + " " + operand).strip()
    return focus[1], " + ".join(selected)


def refusal(location):
    return {"build": f"refused {location}", "status": 1, "class": None, "descriptor": None, "operation": None, "output": ""}


def observation(code, output, cell, listing, stderr=""):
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
            "descriptor": desc, "operation": op, "output": "".join(lines) + stderr}


# The one statement of the run's bounds, in seconds: a build of one shape's sources, and one cell's JVM.
# A process that passes its bound fails the run.
LIMITS = {"build": 240, "cell": 30}
SLOWEST = {"build": 0.0, "cell": 0.0}


def command(args, limit):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=limit)
    return p.returncode, re.sub(r"\x1b\[[0-9;]*m", "", p.stdout)


def timed(kind, start):
    SLOWEST[kind] = max(SLOWEST[kind], monotonic() - start)


def checked(args):
    rc, output = command(args, 90)
    if rc:
        raise ValueError(f"{args[0]} exit {rc}: {output}")
    return output


def diagnose(text, src, names):
    bad = {}
    for line in text.splitlines():
        # scala-cli reports absolute source paths. teq prints its source argument.
        line = line.replace(str(src) + os.sep, "").rstrip()
        location = r"([MCP][\d_]+)\.scala:(\d+):\d+"
        pattern = r"-- .*Error: " + location if line.startswith("-- ") else location + r": error: .*"
        hit = re.fullmatch(pattern, line)
        if hit and hit[1] in names:
            bad.setdefault(hit[1], f"{hit[1]}.scala:{hit[2]}")
    if not bad or "panicked" in text or not re.search(r"^\d+ errors? found$", text, re.M):
        raise ValueError("build failed without a located compiler refusal:\n" + text)
    return bad


def measure(root, sources, cells, scalac, binary, library):
    src = root / "src"
    src.mkdir()
    for name, content in sources.items():
        (src / (name + ".scala")).write_text(content)
    (root / "Launch.java").write_text(LAUNCH)
    checked(["javac", "-d", root, root / "Launch.java"])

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
            if scalac:
                args = ["scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--jvm", "system",
                        "--workspace", root / "ws", "--classpath", library, "-d", dest]
            else:
                args = [binary, "compiler", "build", "--target", "jvm", "--classpath", library, "--products", dest]
            start = monotonic()
            rc, out = command([*args, src / "Common.scala", *(src / (n + ".scala") for n in names)], LIMITS["build"])
            timed("build", start)
            if rc == 0:
                return dest
            if rc != 1:
                raise ValueError(f"compiler exit {rc}: {out}")
            rejected.update(diagnose(out, src, names))

    compile_until_clean(False)
    dest = compile_until_clean(True)
    uses = sorted({cell.use_id for cell in cells.values()} - rejected.keys())
    listings = {}
    if uses:
        text = checked(["javap", "-c", "-s", "-p", "-classpath", dest, *("arrmap." + n + "$" for n in uses)])
        for block in re.split(r"^Compiled from ", text, flags=re.M)[1:]:
            name = re.match(r'"(C\d+)\.scala"', block)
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
                return n, refusal(rejected[component])
        cp = os.pathsep.join(map(str, (dest, library, root)))
        start = monotonic()
        vm = subprocess.run(["java", "-XX:TieredStopAtLevel=1", "-cp", cp, "Launch", n],
                            capture_output=True, text=True, timeout=LIMITS["cell"])
        timed("cell", start)
        return n, observation(vm.returncode, vm.stdout, cell, listings[cell.use_id], vm.stderr)

    return dict(map(run, cells.items()))
