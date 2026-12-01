"""Read the operands of javap's member instructions in the binary's constant pool."""
import atexit
import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import threading
from collections import Counter
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from fixtures import HERE, ROOT, CROSS_PRODUCTS, digest

sys.path.insert(0, str(ROOT / "tests/support"))
from classdiff import ClassFile

sys.path.insert(0, str(ROOT / "tests/classfile"))
from javap_members import read_members

sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import comparable, COLOUR
from harness import SCALAC_BOX, SCALAC_BARE, TEQ_HEAD, scalac_diagnostics

OP = dict(enumerate(("getstatic", "putstatic", "getfield", "putfield", "invokevirtual",
                     "invokespecial", "invokestatic", "invokeinterface", "invokedynamic"), 0xb2))
HANDLE = (None, "getfield", "getstatic", "putfield", "putstatic", "invokevirtual",
          "invokestatic", "invokespecial", "newinvokespecial", "invokeinterface")
INSTRUCTION = re.compile(r"^\s*(\d+): (getstatic|putstatic|getfield|putfield|invoke\w+)\s+#(\d+)")
DESC = re.compile(r"^    descriptor: (\(.*)")
FORMAT = 4
SCALAC = "3.8.4"
RECORD = "scalac.jsonl.gz"


def write_record(path, text):
    with path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as compressed:
        compressed.write(text.encode())


def json_text(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def pack_method(row):
    refs = row.pop("refs")
    row["upstream"], row["libraries"] = [], []
    for i, ref in enumerate(refs):
        family = "upstream" if set(ref[-1].split("+")) & {"a", "b"} else "libraries"
        row[family].append([i, *ref])


def unpack_method(row):
    both = sorted(row.pop("upstream") + row.pop("libraries"))
    if [ref[0] for ref in both] != list(range(len(both))):
        raise ValueError(f"invalid reference indices in {row['method']}")
    row["refs"] = [ref[1:] for ref in both]


def product_classes(product):
    manifest = product / "teq-products.json"
    if manifest.is_file():
        entries = json.loads(manifest.read_text())["products"]
        return {name[:-6]: product / name for entry in entries for name in entry["classes"]}
    return {p.relative_to(product).as_posix()[:-6]: p for p in product.rglob("*.class")}


class Libraries:
    def __init__(self, library):
        self.owners = {}
        self.jdk_internal = set()
        self.library = library
        self.archives = []
        self.index("scala-library", library, "")
        self.jdk = subprocess.Popen(["java", "-Xmx768m", HERE / "JdkClasses.java"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True)
        self.lock = threading.Lock()
        atexit.register(self.close)
        while True:
            line = self.jdk.stdout.readline()
            if not line:
                raise ValueError("JDK class inventory ended early")
            name = line.rstrip("\n")
            if not name:
                break
            name, access = name.split("\t")
            if access == "internal":
                self.jdk_internal.add(name)
            elif access != "public":
                raise ValueError(f"unknown JDK export {access}")
            self.owners[name] = ("JDK", None, name)

    def close(self):
        if self.jdk.stdin.closed:
            return
        self.jdk.stdin.close()
        try:
            status = self.jdk.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.jdk.kill()
            self.jdk.wait(timeout=10)
            raise
        if status:
            raise ValueError(f"JDK reader exit {status}")
        for archive in self.archives:
            archive.close()

    def index(self, origin, path, prefix):
        archive = ZipFile(path)
        self.archives.append(archive)
        for name in archive.namelist():
            if name.startswith(prefix) and name.endswith(".class"):
                owner = name[len(prefix):-6]
                if owner != "module-info":
                    self.owners[owner] = (origin, archive, name)

    @lru_cache(maxsize=512)
    def header(self, owner):
        _, archive, path = self.owners[owner]
        if archive:
            return ClassFile(archive.read(path))
        return ClassFile(self.request(["class", owner]))

    def request(self, args):
        with self.lock:
            self.jdk.stdin.write("\t".join(map(str, args)) + "\n")
            self.jdk.stdin.flush()
            reply = self.jdk.stdout.readline()
            if not reply:
                raise ValueError(f"JDK reader ended during {args[0]}")
            return base64.b64decode(reply.rstrip("\n"), validate=True)


class Scope:
    def __init__(self, parents, client, libraries):
        self.libraries = libraries
        self.client = product_classes(client)
        manifest = client / "teq-products.json"
        self.runtime = {}
        if manifest.is_file():
            self.runtime = {name[:-6]: client / name for name in json.loads(manifest.read_text())["std"]
                            if name.endswith(".class")}
        self.parents = {}
        for product in parents:
            for owner, path in product_classes(product).items():
                self.parents.setdefault(owner, (product.name, path))
        self.headers = {}

    def origin(self, owner):
        if owner in self.client:
            return "client"
        if owner in self.libraries.owners:
            return self.libraries.owners[owner][0]
        if owner in self.parents:
            return self.parents[owner][0]
        if owner in self.runtime:
            return "teq std"
        return "JVM array" if owner.startswith("[") else "unresolved"

    def header(self, owner):
        if owner not in self.headers:
            if owner in self.client:
                cls = ClassFile(self.client[owner].read_bytes())
                for kind, members in (("field", cls.fields), ("method", cls.methods)):
                    seen = set()
                    for _, name, desc, _ in members:
                        if (name, desc) in seen:
                            raise ValueError(f"duplicate client {kind} {owner}.{name}:{desc}")
                        seen.add((name, desc))
            elif owner in self.libraries.owners:
                return self.libraries.header(owner)
            elif owner in self.parents:
                cls = ClassFile(self.parents[owner][1].read_bytes())
            else:
                cls = ClassFile(self.runtime[owner].read_bytes())
            self.headers[owner] = cls
        return self.headers[owner]

    def declarations(self, owner, field, name, desc):
        if self.origin(owner) in {"unresolved", "JVM array"}:
            return set()
        cls = self.header(owner)
        if any(row[1:3] == (name, desc) for row in (cls.fields if field else cls.methods)):
            return {owner}
        if name == "<init>":
            return set()
        if not field and cls.super:
            found = self.declarations(cls.super[1], field, name, desc)
            if found:
                return found
        found = set()
        for _, interface in cls.interfaces:
            found.update(self.declarations(interface, field, name, desc))
        if field and not found and cls.super:
            return self.declarations(cls.super[1], field, name, desc)
        return found

    def ref(self, opcode, operand):
        tag, (_, owner), (_, name, desc) = operand
        origin = self.origin(owner)
        if origin == "client":
            inherited = {self.origin(base) for base in self.declarations(owner, tag == "field", name, desc)}
            if inherited == {"client"}:
                return None
            origin = "+".join(sorted(inherited)) or "unresolved"
        if tag == "field":
            interface = None if origin == "unresolved" else bool(self.header(owner).access & 0x200)
        else:
            interface = tag == "imethod"
        return [opcode, owner, name, desc, interface, origin]

    def producer_owners(self, refs):
        owners = set()
        for opcode, owner, name, desc, _, _ in refs:
            if self.origin(owner) not in {"a", "b", "client"}:
                continue
            owners.add(owner)
            field = opcode.split("/")[-1] in {"getfield", "putfield", "getstatic", "putstatic"}
            owners.update(self.declarations(owner, field, name, desc))
        return owners & self.parents.keys()


def operands(scope, opcode, operand):
    if opcode == "invokedynamic":
        return [ref for arg in operand[1][1] if arg[0] == "handle"
                if (ref := scope.ref("invokedynamic/" + HANDLE[arg[1]], arg[2]))]
    ref = scope.ref(opcode, operand)
    return [ref] if ref else []


def binary_methods(scope):
    rows = []
    for owner in sorted(scope.client):
        cls = scope.header(owner)
        if owner != cls.this[1]:
            raise ValueError(f"client class identity differs for {owner}")
        for _, name, desc, attrs in cls.methods:
            code = dict(attrs).get("Code")
            refs = [ref for _, op, *args in code[2] if op in OP
                    for ref in operands(scope, OP[op], args[0])] if code else []
            rows.append({"method": [owner, name, desc], "refs": refs})
    return rows


def disassemble(scope):
    """A method's name and descriptor, including synthetic methods, are the class file's exact key."""
    result = []
    files = sorted(scope.client.items())
    for start in range(0, len(files), 24):
        block = files[start:start + 24]
        dump = scope.libraries.request(["javap", "-p", "-s", "-c", "-v", *(p for _, p in block)])
        texts = re.split(r"^Classfile ", dump.decode("utf-8", "replace"), flags=re.M)
        if len(texts) != len(block) + 1:
            raise ValueError("javap class count differs from the client manifest")
        for (owner, path), text in zip(block, texts[1:]):
            cls = scope.header(owner)
            if text.splitlines()[0] != str(path) or cls.this[1] != owner:
                raise ValueError(f"javap class identity differs for {path}")
            methods = iter(cls.methods)
            expected = []
            seen = []
            for line in text.splitlines():
                desc = DESC.match(line)
                if desc:
                    if expected != seen:
                        raise ValueError(f"javap omitted member instructions in {owner}.{name}")
                    _, name, signature, attrs = next(methods)
                    if signature != desc[1]:
                        raise ValueError(f"javap method descriptor differs in {owner}.{name}")
                    refs = []
                    result.append({"method": [owner, name, signature], "refs": refs})
                    code = dict(attrs).get("Code")
                    expected = [(pc, OP[op]) for pc, op, *_ in code[2] if op in OP] if code else []
                    seen = []
                elif ins := INSTRUCTION.match(line):
                    _, pc, opcode, cp = ins[0], int(ins[1]), ins[2], int(ins[3])
                    seen.append((pc, opcode))
                    operand = cls.resolve(cp)
                    refs.extend(operands(scope, opcode, operand))
            if expected != seen or next(methods, None) is not None:
                raise ValueError(f"javap omitted methods or instructions in {owner}")
    return result


def first_scalac_error(log):
    text = COLOUR.sub("", log)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        box = SCALAC_BOX.match(line) or SCALAC_BARE.match(line)
        if box and box[1] == "Error":
            # The numeric gutter can be right-aligned when different source lines have different widths.
            rendering = re.sub(r"^ +(\d+ \|)", r"\1", "\n".join(lines[i:]), flags=re.M)
            severity, file, row, col, message = scalac_diagnostics(rendering)[0]
            match = re.match(r"-- \[(E\d+)\]", line)
            if not message or (file and not col):
                raise ValueError(f"unread scalac error: {line}")
            return {"severity": severity, "file": file, "line": row if file else None, "column": col if file else None,
                    "id": match[1] if match else None, "message": list(message)}
    return None


def judgment(d):
    return comparable(d["severity"], d["file"], d["line"], d["column"], d["message"])[0]


def producer_rows(scope, used):
    rows = []
    owners = sorted(used & scope.parents.keys())
    listings = []
    if owners:
        dump = scope.libraries.request(["javap", "-p", "-s", *(scope.parents[o][1] for o in owners)])
        listings = read_members(dump.decode("utf-8", "replace"), len(owners))
    for owner, listing in zip(owners, listings):
        cls = scope.header(owner)
        actual = []
        for kind, declared in (("field", cls.fields), ("method", cls.methods)):
            for flags, name, desc, _ in declared:
                actual.append((owner.rsplit("/", 1)[-1] if name == "<init>" else name, desc))
                rows.append([owner, kind, name, desc, flags])
        if Counter(listing) != Counter(actual):
            raise ValueError(f"javap -p -s producer rows differ from the class file: {owner}")
    return sorted(rows)


def modules_of(path):
    return [m for m in ("a", "b", "c") if (path / m).is_dir()] if (path / "b").is_dir() else ["a", "main"]


def generator_digest():
    return digest([HERE / p for p in ("capture.py", "observe.py", "fixtures.py", "MemberFamilies.scala",
                                      "JdkClasses.java")] +
                  [ROOT / "tests" / p for p in ("support/module-scalac.sh", "support/gate-reader.sh",
                                                "support/classdiff.py", "board/OracleCapture.java",
                                                "scala3-typing/harness.py", "classfile/javap_members.py")], ROOT)


def fixture_inputs(path):
    modules = modules_of(path)
    return [p for p in path.rglob("*") if p.is_file()
            and (p.suffix == ".scala" and p.relative_to(path).parts[0] in modules
                 or p.name in ("generate.py", "sourceroots.txt"))]


def head(fixtures):
    return {"format": FORMAT, "scalac": SCALAC,
            "columns": ["reference index", "opcode", "owner", "name", "descriptor", "interface", "origin"],
            "generator": generator_digest(),
            "sources": digest([p for path in fixtures.values() for p in fixture_inputs(path)], ROOT)}


def declaration_lines(key, paths, product):
    lines = sorted({line for p in paths for line in p.read_text().splitlines() if line})
    if product is not None:
        (product / key).write_text("".join(line + "\n" for line in lines))
    return lines


def save_files(source, target, extensions):
    target.mkdir()
    for p in source.rglob("*"):
        if p.suffix in extensions and p.is_file():
            dest = target / p.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)


def scalac_record(name, path, work, libraries, product=None):
    records = []
    case = work / name
    modules = modules_of(path)
    outcome = json.loads((case / "outcome.json").read_text())
    refused = outcome.get("refused")
    if refused:
        error = outcome["diagnostic"]
        rows = [{"refused": refused, "diagnostic": error}]
    else:
        scope = Scope([case / m for m in modules[:-1]], case / modules[-1], libraries)
        rows = disassemble(scope)
        if name in CROSS_PRODUCTS:
            rows.append({"producer": producer_rows(scope, scope.parents.keys())})
        if not any("method" in r for r in rows):
            rows.append({"empty": True})
    if "whole_refused" in outcome:
        rows.append({"whole_refused": outcome["whole_refused"]})
    for row in rows:
        records.append(dict(fixture=name, **row))
    successful = modules[:modules.index(refused)] if refused else modules
    lines = declaration_lines("families.tsv", [case / (m + ".families") for m in successful], product)
    if product is not None:
        if not refused:
            save_files(case / modules[-1], product / "oracle", {".class"})
        for m in modules[:-1]:
            if m == refused:
                break
            save_files(case / m, product / m, {".class", ".tasty"})
    records.sort(key=lambda row: row.get("method", []))
    return records, {"families.tsv": lines}


def cross_record(name, module, case, rows, product=None):
    built = all("refused" not in r and "producer_refused" not in r for r in rows)
    lines = declaration_lines("over-teq.tsv", [case / "over-teq.families"] if built else [], product)
    if product is not None and built:
        save_files(case / "over-teq" / module, product / "oracle-teq", {".class"})
    records = [dict(fixture=name, over="teq", **r) for r in rows]
    records.sort(key=lambda row: row.get("method", []))
    return records, {"over-teq.tsv": lines}


def fixture_record(name, path, work, library, libraries):
    from capture import cross_client

    records, declarations = scalac_record(name, path, work, libraries)
    if name in CROSS_PRODUCTS:
        modules = modules_of(path)
        case = work / name
        rows = cross_client(path, modules, case, library, libraries)
        cross, facts = cross_record(name, modules[-1], case, rows)
        records.extend(cross)
        declarations.update(facts)
    return records, declarations


def check_fixture(name, actual, expected, facts, expected_facts):
    from itertools import zip_longest
    for i, (got, want) in enumerate(zip_longest(actual, expected)):
        if got != want:
            raise ValueError(f"{name}: regenerated record {i + 1} differs: expected {want}, got {got}")
    for table in sorted(expected_facts.keys() | facts.keys()):
        for i, (got, want) in enumerate(zip_longest(facts[table], expected_facts[table])):
            if got != want:
                raise ValueError(f"{name}: regenerated {table} line {i + 1} differs: expected {want}, got {got}")


def oracle(fixtures, work, library, check):
    from check import read_record
    if check:
        expected, expected_facts = read_record(HERE / RECORD, fixtures)
    libraries = Libraries(library)
    lines = []
    count = 0
    try:
        for name, path in sorted(fixtures.items()):
            rows, declarations = fixture_record(name, path, work, library, libraries)
            if check:
                check_fixture(name, rows, expected[name], declarations, expected_facts[name])
            count += len(rows)
            for row in rows:
                if "method" in row:
                    pack_method(row)
                lines.append(json_text(row))
            lines.append(json_text({"fixture": name, "declarations": declarations}))
    finally:
        libraries.close()
    payload = "\n".join(lines) + "\n"
    meta = head(fixtures)
    meta["records"] = hashlib.sha256(payload.encode()).hexdigest()
    write_record(work / RECORD, json_text(meta) + "\n" + payload)
    return (f"{count} of {count} match the record" if check else
            f"{count} records of {len(fixtures)} fixtures in {work}")
