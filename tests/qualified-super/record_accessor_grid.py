#!/usr/bin/env python3
"""Record the accessor overload grid against a Scala 2 or Scala 3 producer.

record_accessor_grid.py OUT --producer VERSION --base TEQ [--head TEQ] [--case KIND ...]
writes the sources, stage logs and table.tsv under OUT. Use a fresh output
directory. Each compiler builds the client against the same jar.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import os
import shlex
from pathlib import Path
import subprocess
import zipfile

from accessor_grid import cases, write_pair
from library import ClassFile
from run import LIB
from witnesses import field


def invoke(work, stage, cmd):
    process = subprocess.run(cmd, cwd=work, text=True, capture_output=True, timeout=120)
    output = process.stdout + process.stderr
    (work / f"{stage}.log").write_text(output)
    lines = output.strip().splitlines()
    with (work / "commands.tsv").open("a") as stream:
        csv.writer(stream, delimiter="\t", lineterminator="\n").writerow(
            [stage, process.returncode, lines[-1] if lines else "", shlex.join(map(str, cmd))])
    return process.returncode, output.replace(str(work) + "/", "").strip()


def client(work, label, teq, jar):
    if teq is None:
        cmd = ["scala-cli", "compile", "-S", "3.8.4", "--server=false", "-color:never",
               "--classpath", jar, "Client.scala", "-d", label]
    else:
        cmd = [teq, "compiler", "build", "--no-cache", "--target", "jvm",
               "--classpath", os.pathsep.join((str(jar), str(LIB))), "Client.scala", "-o", label]
    status, output = invoke(work, label + "-build", cmd)
    if status:
        return "client build", status, output
    cp = os.pathsep.join(map(str, (work / label, jar, LIB)))
    status, output = invoke(work, label + "-run", ["java", "-cp", cp, "Main" if teq is None else "TeqMain"])
    return "run", status, output


def observe(args, case):
    write_pair(args.directory, case)
    work = args.directory / case.name
    classes = work / "producer"
    classes.mkdir()
    java = work / "Parent.java"
    if java.exists():
        rc, output = invoke(work, "javac", ["javac", "-d", classes, java])
        if rc:
            raise RuntimeError(output)
    cmd = ["scala-cli", "compile", "-S", args.producer, "--server=false", "-nowarn"]
    if args.producer == "3.8.4":
        cmd.append("-color:never")
    rc, output = invoke(work, "producer", [*cmd, "--classpath", classes, "Library.scala", "-d", classes])
    if rc:
        return [case.name, case.certain, "producer", rc, field(output), *[""] * 6]
    cls = ClassFile((classes / ("grid_" + case.name) / "Calls.class").read_bytes())
    names = [n for flags, n, _, _ in cls.methods if flags & 0x400 and "$$super$" in n]
    if len(names) != 2 or names[0] != names[1]:
        raise ValueError(f"{case.name}: expected two same-named abstract accessor rows, found {names}")
    jar = work / "library.jar"
    with zipfile.ZipFile(jar, "w") as archive:
        for path in sorted(classes.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(classes))
    row = [case.name, case.certain]
    for name, binary in (("scalac", None), ("base", args.base), ("head", args.head)):
        if name == "head" and binary is None:
            row.extend(["", "", ""])
        else:
            stage, rc, output = client(work, name, binary, jar)
            row.extend((stage, rc, field(output)))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--producer", required=True, choices=("2.13.18", "3.8.4"))
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--head", type=Path)
    parser.add_argument("--case", action="append", choices=[c.name for c in cases()])
    args = parser.parse_args()
    args.directory = args.directory.resolve()
    args.base = args.base.resolve(strict=True)
    if args.head:
        args.head = args.head.resolve(strict=True)
    rows = [c for c in cases() if not args.case or c.name in args.case]
    args.directory.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=int(os.environ.get("JOBS", "2"))) as pool:
        with (args.directory / "table.tsv").open("w") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["kind", "certain", *(f"{compiler} {col}" for compiler in ("scalac", "base", "head")
                                                 for col in ("stage", "exit", "output"))])
            writer.writerows(pool.map(lambda c: observe(args, c), rows))
    print(f"{len(rows)} accessor grid observations with Scala {args.producer}")


if __name__ == "__main__":
    main()
