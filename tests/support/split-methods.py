#!/usr/bin/env python3
"""Print the producer's indexed JVM methods and the client's method invocation instructions.

Each input can be a jar or a directory of class files. Method indices are zero-based.
A call records the symbolic owner in the instruction, including when it inherits the method.
"""
import argparse
import difflib
import json
import sys
from pathlib import Path
from zipfile import ZipFile

from classdiff import ClassFile


INVOKES = {0xb6: "invokevirtual", 0xb7: "invokespecial", 0xb8: "invokestatic", 0xb9: "invokeinterface"}


def classes(path):
    if path.is_dir():
        for file in sorted(path.rglob("*.class")):
            yield ClassFile(file.read_bytes())
    else:
        with ZipFile(path) as jar:
            for name in sorted(jar.namelist()):
                if name.endswith(".class"):
                    yield ClassFile(jar.read(name))


def listing(producer, client):
    for cls in classes(producer):
        owner = cls.this[1]
        for index, (flags, name, desc, _) in enumerate(cls.methods):
            print("method", owner, index, name, desc, f"0x{flags:04x}", sep="\t")
    for cls in classes(client):
        for name, desc, pc, opcode, kind, owner, target, signature in calls(cls):
            print("call", cls.this[1], name, desc, pc, opcode, kind, owner, target, signature, sep="\t")


def calls(cls):
    for _, name, desc, attrs in cls.methods:
        for attr, code in attrs:
            if attr == "Code":
                for pc, opcode, operand, *_ in code[2]:
                    if opcode in INVOKES:
                        kind, (_, owner), (_, target, signature) = operand
                        yield name, desc, pc, INVOKES[opcode], kind, owner, target, signature


def producer_classes(path):
    manifest = path / "teq-products.json"
    if manifest.is_file():
        for product in json.loads(manifest.read_text())["products"]:
            yield from (name.removesuffix(".class") for name in product["classes"])
    elif path.is_dir():
        yield from (file.relative_to(path).as_posix()[:-6] for file in path.rglob("*.class"))
    else:
        with ZipFile(path) as jar:
            yield from (name[:-6] for name in jar.namelist() if name.endswith(".class"))


def producer_calls(producers, client, source_dir):
    owners = {owner for path in producers for owner in producer_classes(path)}
    source_names = None
    if source_dir is not None:
        source_names = {path.name for path in source_dir.rglob("*") if path.suffix in (".scala", ".java")}
    found_client = False
    for cls in classes(client):
        if source_names is not None and dict(cls.attributes).get("SourceFile") not in source_names:
            continue
        found_client = True
        # Order methods by signature, retaining instruction order within each method.
        for name, desc, pc, opcode, _, owner, target, signature in sorted(calls(cls)):
            if owner in owners:
                yield f"call {cls.this[1]} {name} {owner} {target} {signature} {opcode}\n"
    if not found_client:
        raise ValueError(f"no client classes in {client} for the requested sources")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", type=Path, help="compare producer calls with this expectation")
    mode.add_argument("--calls", action="store_true", help="print only calls into the producers")
    parser.add_argument("--sources", type=Path, help="limit the client to classes with a SourceFile in this directory")
    parser.add_argument("producer", nargs="+", type=Path)
    parser.add_argument("client", type=Path)
    args = parser.parse_args()
    if args.calls or args.check:
        try:
            actual = list(producer_calls(args.producer, args.client, args.sources))
        except (OSError, ValueError) as error:
            sys.exit(str(error))
        if args.check:
            expected = args.check.read_text().splitlines(keepends=True)
            sys.stdout.writelines(difflib.unified_diff(expected, actual, str(args.check), str(args.client)))
            sys.exit(actual != expected)
        sys.stdout.writelines(actual)
    elif len(args.producer) == 1:
        listing(args.producer[0], args.client)
    else:
        parser.error("multiple producers require --calls or --check")
