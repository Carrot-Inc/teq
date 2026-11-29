#!/usr/bin/env python3
"""Check imported scala-library super accessors against Scala 3.8.4 on the JVM.
--record runs scala-cli to write the reference. --inventory JAR lists every
abstract accessor row. --check runs teq on JVM, JS and interpreter and compares
the differences to pending-library.txt. JVM member listings include inherited and uncalled
accessors. Sources and dispatch recipes are in library/.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from record import first_message
from run import HERE, LIB, NODE, OUT, TEQ, check_pending, command, pending_args
from witnesses import field

sys.path.insert(0, str(HERE.parent / "support"))
from classdiff import ClassFile


def inventory(jar):
    with zipfile.ZipFile(jar) as archive:
        for path in sorted(archive.namelist()):
            if not path.endswith(".class"):
                continue
            data = archive.read(path)
            if b"$$super$" not in data:
                continue
            cls = ClassFile(data)
            if cls.access & 0x200:
                for flags, name, desc, _ in cls.methods:
                    if flags & 0x400 and "$$super$" in name:
                        yield f"{cls.this[1]}\t{flags:#06x}\t{name}\t{desc}"


def members(classes):
    cls = ClassFile((classes / "C.class").read_bytes())
    listing = []
    invokes = {0xb6: "invokevirtual", 0xb7: "invokespecial", 0xb8: "invokestatic", 0xb9: "invokeinterface"}
    seen = set()
    with zipfile.ZipFile(LIB) as library:
        while True:
            for flags, name, desc, attrs in cls.methods:
                if "$$super$" not in name or (name, desc) in seen:
                    continue
                seen.add((name, desc))
                listing.append(f"{cls.this[1]} {flags:#06x} {name}{desc}")
                code = dict(attrs).get("Code")
                if code is None:
                    continue
                for _, op, operand, *_ in code[2]:
                    if op in invokes:
                        _, (_, owner), (_, target, signature) = operand
                        listing.append(f"  {invokes[op]} {owner}.{target}{signature}")
            if cls.super is None:
                break
            try:
                data = library.read(cls.super[1] + ".class")
            except KeyError:
                break
            cls = ClassFile(data)
    return "\n".join(listing)


def observe(source, work, record, teq=None):
    name = source.stem
    row = work / name
    row.mkdir()
    src = row / "Main.scala"
    shutil.copyfile(source, src)
    classes = row / "classes"
    if record:
        p = subprocess.run(["scala-cli", "compile", "-S", "3.8.4", "--server=false", "-color:never",
                            src, "-d", classes], cwd=row, capture_output=True, text=True, timeout=120)
        if p.returncode:
            if p.returncode != 1 or " error found" not in p.stderr:
                raise RuntimeError(p.stderr)
            result = ("refused", first_message(p.stderr.split("-- ", 1)[1]))
        else:
            result = ("out", "")
    else:
        build = [teq, "compiler", "build", "--no-cache", "--classpath", LIB, src]
        result = command([*build, "--target", "jvm", "-o", classes], row, "jvm build", compile_step=True)
    if result[0] == "out":
        yield name, "members", "out", members(classes)
        main = ["-cp", os.pathsep.join(map(str, (classes, LIB))), "Main" if record else "TeqMain"]
        if name == "NoStackTrace":
            yield name, "unsuppressed", *command(["java", "-Dscala.control.noTraceSuppression=true", *main], row, "java")
        result = command(["java", *main], row, "java")
    else:
        yield name, "members", *result
        if name == "NoStackTrace":
            yield name, "unsuppressed", *result
    yield name, "jvm", *result
    if not record:
        js = row / "out.js"
        result = command([*build, "--std=scala-library", "-o", js], row, "js build", compile_step=True)
        if result[0] == "out":
            result = command([NODE, js], row, "node")
        yield name, "js", *result
        yield name, "interp", *command([teq, "interp", "--no-cache", "--classpath", LIB, src], row, "interp", compile_step=True)


def main():
    if sys.argv[1:2] == ["--inventory"]:
        print("\n".join(inventory(Path(sys.argv[2]))))
        return 0
    record = sys.argv[1:] == ["--record"]
    args = None if record else pending_args(__doc__, HERE / "pending-library.txt")
    sources = sorted((HERE / "library").glob("*.scala"))
    reference = HERE / "expected-library.tsv"
    teq = None
    if not record:
        binary = shutil.which(TEQ)
        if binary is None:
            raise ValueError(f"missing executable: {TEQ}")
        teq = Path(binary).resolve()
    for version in ("3.8.4", "2.13.18"):
        jar = LIB.parents[1] / version / f"scala-library-{version}.jar"
        rows = list(inventory(jar))
        if rows != (HERE / "library" / "inventory.tsv").read_text().splitlines():
            raise ValueError(f"accessor rows differ in {jar.name}")
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        with ThreadPoolExecutor(max_workers=int(os.environ.get("JOBS", "2"))) as pool:
            groups = pool.map(lambda s: list(observe(s, Path(work), record, teq)), sources)
            rows = [(n, leg, kind, field(value)) for group in groups for n, leg, kind, value in group]
    if record:
        reference.write_text("".join("\t".join(row) + "\n" for row in rows))
        print(f"{len(rows)} scala-library reference observations")
        return 0
    expected = {}
    for line in reference.read_text().splitlines():
        n, leg, kind, value = line.split("\t")
        expected[n, leg] = kind, value
    reference_cells = {(s.stem, leg) for s in sources for leg in ("jvm", "members")}
    reference_cells.add(("NoStackTrace", "unsuppressed"))
    if reference_cells != expected.keys():
        raise ValueError("scala-library witnesses and reference cells disagree")
    table = ["# witness\tleg\tteq status\tteq\tscalac status\tscalac"]
    pending = set()
    for n, leg, kind, value in rows:
        ref_kind, ref_value = expected[n, "jvm" if leg in ("js", "interp") else leg]
        table.append("\t".join((n, leg, kind, value, ref_kind, ref_value)))
        if kind == "crash" and value.endswith(": timeout"):
            raise RuntimeError(f"{n} {leg}: {value}")
        if (kind, value) != (ref_kind, ref_value):
            pending.add("\t".join((n, leg, kind, value, ref_value)))
    (OUT / "library.tsv").write_text("\n".join(table) + "\n")
    return check_pending(args.pending, "scala-library", pending, args.update, args.add_new)


if __name__ == "__main__":
    sys.exit(main())
