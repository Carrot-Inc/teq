"""Source probes for erasure decisions outside the generated type-by-position matrix."""
import csv
import os
from pathlib import Path
import subprocess
from time import monotonic

from observe import (HERE, LIMITS, CompilerFailure, checked, compile_cells, compiler, diagnose, instructions,
                     jvm_text, member_records, read_class, scalac)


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


def output(cmd):
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=LIMITS["cell"])
    if proc.returncode < 0 or "Could not find or load main class" in proc.stderr:
        raise ValueError(f"{cmd[0]} exit {proc.returncode}: {proc.stderr}")
    return {"build": "built", "status": proc.returncode, "output": proc.stdout}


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


def js_main(root, key, source, binary, classpath):
    script = root / (key + ".js")
    diag = root / (key + ".jsonl")
    args = [binary, "compiler", "build", "--diagnostics", diag, "-o", script, "--std", "scala-library",
            "--classpath", os.pathsep.join(map(str, classpath)), source]
    status, text = compiler(args, False, LIMITS["build"], diag)
    if status == 1:
        return {"build": diagnose(text, source.parent, {key}, diag)[key]}
    if not script.is_file():
        raise ValueError(f"{key}: missing emitted program")
    return output(["node", script])


def split_client(root, key, source, main, oracle, library, binary):
    # The client loads the retained bodies from the same scalac product.
    directory = root / key
    directory.mkdir()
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
        return js_main(directory, key, client, binary, [library, jar])
    dest = directory / "client"
    dest.mkdir()
    status, text = compiler([*scalac(directory / "client-work", dest), "--classpath", jar, client],
                            True, LIMITS["build"])
    if status == 1:
        return {"build": diagnose(text, directory, {key})[key]}
    return output(java_main(main, [dest, library, jar]))


def collect(root, group, oracle, library, binary, times):
    src = root / "src"
    src.mkdir(parents=True)
    records = {}

    def read(key, action, *args):
        start = monotonic()
        try:
            records[key] = action(*args)
        except CompilerFailure as failure:
            records[key] = {"compiler_failure": failure.kind}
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
            read(key, js_main, root, key, path, binary, [library])
        else:
            batches["check" if mode == "check" else "jvm"][key] = (path, marker)
    def read_program(dest, key, data):
        _, marker = data
        mode, *args = marker.split()
        if mode in ("jvm", "js"):
            return output(java_main(args[0], [dest, *classpath]))
        if mode == "check":
            return {"build": "built"}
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

        part = compile_cells(directory, src, pending, oracle, build, read_program, times)
        records.update(part)
    return records
