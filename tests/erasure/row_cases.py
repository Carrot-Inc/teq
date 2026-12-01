"""Source probes for erasure decisions outside the generated type-by-position matrix."""
import atexit
import csv
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import mkdtemp
from time import monotonic

from observe import (HERE, LIMITS, build_stage, checked, compile_cells, diagnose, instructions, jvm_text,
                     member_records, portable, program_stages, read_class, roots, run_stage, scalac)
from program_observation import bounded


def cases():
    for path in sorted((HERE / "rows").glob("*.scala")):
        source = path.read_text()
        header = source.splitlines()[0]
        if not header.startswith("// observe "):
            raise ValueError(f"{path}: missing observation")
        marker = header.removeprefix("// observe ")
        yield path.stem, ("row", marker, 0, "row"), source


def table_rows(path):
    with path.open() as source:
        rows = csv.DictReader(source, delimiter="\t")
        fields = rows.fieldnames or []
        if len(fields) != len(set(fields)):
            raise ValueError(f"{path}: duplicate column name")
        yield from rows


def audit_rows(path):
    by_cell = {}
    ids = set()
    for row in table_rows(path):
        key = row["row"]
        if not key or key in ids:
            raise ValueError(f"{path}: missing or duplicate row {key!r}")
        ids.add(key)
        for field in ("cell", "second cell"):
            cell = row[field]
            if cell and cell != "-":
                by_cell.setdefault(cell, []).append(key)
    return {cell: ",".join(sorted(keys)) for cell, keys in by_cell.items()}


def java_main(name, classpath):
    return ["java", "-cp", os.pathsep.join(map(str, classpath)), name]


def output(cmd, tokens):
    """A program's row, with its run under "stages"."""
    stage, _, stderr = run_stage("program", cmd, LIMITS["cell"], tokens, program=True)
    if stage["timed_out"]:
        raise subprocess.TimeoutExpired(cmd, LIMITS["cell"])
    if stage["exit"] < 0 or "Could not find or load main class" in stderr:
        raise ValueError(f"{cmd[0]} exit {stage['exit']}: {stderr}")
    return {"build": "built", "status": stage["exit"], "output": stage["stdout"], "stages": [stage]}


def alone(built, key, source, diag, tokens, row):
    """The row of a program that was built by itself: `row` makes it once the build has succeeded."""
    stage, text, failure = built
    files = {source.name}
    if failure:
        return {"compiler_failure": failure, "stages": program_stages([stage], [], files, True, tokens)}
    if stage["exit"] == 1:
        return {"build": diagnose(text, source.parent, {key}, diag)[key],
                "stages": program_stages([stage], [], files, False, tokens)}
    made = row()
    return made | {"stages": program_stages([stage], made["stages"], files, False, tokens)}


def members(dest, marker):
    mode, owner, name = marker.split()
    cls = read_class(dest, owner.replace(".", "/"))
    selected = [m for m in cls.methods if m[1] == name]
    row = {"build": "built", "owner": owner, "member": name}
    if mode == "members":
        return row | {"members": member_records(selected)}
    if mode == "calls":
        method, = selected
        calls = []
        for _, op, operand, *_ in instructions(method):
            if op in (0xb6, 0xb7, 0xb8, 0xb9):
                _, (_, owner), (_, member, descriptor) = operand
                calls.append(jvm_text(owner + "." + member + descriptor))
        return row | {"calls": calls}
    if mode != "class-constants":
        raise ValueError(f"unknown observation {marker}")
    method, = selected
    classes = []
    for op in instructions(method):
        if op[1] in (0x12, 0x13) and op[2][0] == "class":
            classes.append(op[2][1])
        if op[1] == 0xb2 and op[2][2][1] == "TYPE":
            classes.append(op[2][1][1] + ".TYPE")
    return row | {"class-constants": classes}


# The class path of the tree's reader of pickles: compiled once a process, into a directory of its own.
READER = []
# Past the bound of 300 s gate_reader sets on its compilation.
READER_SECONDS = 330


def reader():
    """scalac reading pickles as its own compilation units (tests/tasty/fromtasty/Gate.scala), compiled as every
    suite of the tree compiles it."""
    if not READER:
        work = mkdtemp(prefix="teq-erasure-reader.")
        atexit.register(shutil.rmtree, work, True)
        status, timed_out, stdout, stderr = bounded(
            ["bash", "-c", '. tests/support/gate-reader.sh && gate_reader "$1"', "reader", work], READER_SECONDS,
            cwd=HERE.parents[1])
        if status or timed_out or not stdout.strip():
            raise ValueError(f"the pickle reader was not compiled (exit {status}"
                             f"{', timed out' if timed_out else ''}): {stderr.decode()}")
        READER.append(stdout.decode().strip())
    return READER[0]


def pickles(directory, dest, key, source, marker, classpath, tokens):
    """`fromtasty <package>`: scalac reads the pickles the build wrote for the package, each as a compilation
    unit of its own: "read", or the lines of its refusal. The reader ends well with nothing on its error stream
    and one of two verdicts, so the field holds all it did."""
    _, package = marker.split()
    files = sorted((dest / package).glob("*.tasty"))
    if not files:
        raise ValueError(f"{key}: the product holds no pickle of {package}")
    jobs = directory / (key + ".jobs")
    jobs.write_text("\t".join(["read", key, os.pathsep.join(map(str, [dest, *classpath])), *map(str, files)]) + "\n")
    proc = subprocess.run(["java", "-cp", reader(), "gate", jobs], capture_output=True, text=True,
                          timeout=LIMITS["build"])
    verdict, *lines = proc.stdout.splitlines() or [""]
    verdicts = ((f"ok {key}", False), (f"FAIL {key}", True))
    if proc.returncode or proc.stderr or (verdict, bool(lines)) not in verdicts:
        raise ValueError(f"{key}: the pickle reader ended {proc.returncode} outside its two verdicts: "
                         f"{proc.stdout}{proc.stderr}")
    # The reader names a unit by the path its pickle holds: the source as the compiler was given it, or as seen
    # from the directory the compiler ran in.
    for written in (str(source), os.path.relpath(source)):
        lines = [line.replace(written, source.name) for line in lines]
    return {"build": "built", "package": package, "pickles": portable(lines, tokens["$WORK"], Path.home()) or "read"}


def js_main(root, key, source, binary, classpath, tokens):
    script = root / (key + ".js")
    diag = root / (key + ".jsonl")
    args = [binary, "compiler", "build", "--diagnostics", diag, "-o", script, "--std", "scala-library",
            "--classpath", os.pathsep.join(map(str, classpath)), source]

    def run():
        if not script.is_file():
            raise ValueError(f"{key}: missing emitted program")
        return output(["node", script], tokens)

    return alone(build_stage(args, False, diag, tokens), key, source, diag, tokens, run)


def split_client(root, key, source, main, oracle, library, binary):
    # The client loads the retained bodies from the same scalac product.
    directory = root / key
    directory.mkdir()
    tokens = roots(directory, root, library)
    lib_text, client_text = source.split("// client\n")
    lib = directory / "Library.scala"
    lib.write_text(lib_text)
    client = directory / (key + ".scala")
    client.write_text(client_text)
    products = directory / "lib"
    products.mkdir()
    checked([*scalac(directory / "lib-work", products), lib], scala=True)
    jar = directory / "library.jar"
    checked(["jar", "--create", "--file", jar, "-C", products, "."])
    if not oracle:
        return js_main(directory, key, client, binary, [library, jar], tokens)
    dest = directory / "client"
    dest.mkdir()
    built = build_stage([*scalac(directory / "client-work", dest), "--classpath", jar, client], True, None, tokens)
    return alone(built, key, client, None, tokens, lambda: output(java_main(main, [dest, library, jar]), tokens))


def collect(root, group, oracle, library, binary, times):
    src = root / "src"
    src.mkdir(parents=True)
    records = {}

    def read(key, action, *args):
        start = monotonic()
        records[key] = action(*args)
        times[key] = monotonic() - start

    classpath = [library]
    if any(key in ("s48-25", "s48-25-more") for key, _, _ in group):
        classes = root / "java-classes"
        classes.mkdir()
        checked(["javac", "-d", classes, HERE / "fixtures/JavaVarargs.java"])
        jar = root / "java-varargs.jar"
        checked(["jar", "--create", "--file", jar, "-C", classes, "."])
        classpath.append(jar)
    batches = {"jvm": {}, "check": {}}
    for key, meta, source in group:
        marker = meta[1]
        mode, *args = marker.split()
        path = src / (key + ".scala")
        path.write_text(source)
        if mode == "split-js":
            read(key, split_client, root, key, source, args[0], oracle, library, binary)
        elif mode == "js" and not oracle:
            read(key, js_main, root, key, path, binary, [library], roots(src, root, library))
        else:
            batches["check" if mode == "check" else "jvm"][key] = (path, marker)
    def read_program(dest, key, data):
        source, marker = data
        mode, *args = marker.split()
        if mode in ("jvm", "js"):
            return output(java_main(args[0], [dest, *classpath]), tokens)
        if mode == "check":
            return {"build": "built"}
        if mode == "fromtasty":
            return pickles(directory, dest, key, source, marker, classpath, tokens)
        return members(dest, marker)

    for batch, pending in batches.items():
        if not pending:
            continue
        directory = root / batch
        directory.mkdir()

        def build(dest, diag, inputs):
            if oracle:
                args = scalac(directory / "work", dest)
            elif batch == "check":
                args = [binary, "compiler", "check", "--std", "scala-library", "--diagnostics", diag]
            else:
                args = [binary, "compiler", "build", "--target", "jvm", "--all-mains", "--products", dest,
                        "--diagnostics", diag]
            return [*args, "--classpath", os.pathsep.join(map(str, classpath)), *(p for p, _ in inputs.values())]

        tokens = roots(src, directory, library)
        part = compile_cells(directory, src, pending, oracle, build, read_program, times, tokens)
        records.update(part)
    return records
