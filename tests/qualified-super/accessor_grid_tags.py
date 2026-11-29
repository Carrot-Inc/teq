"""Parameter tags in the generated accessors, measured against the readers' match arms."""
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/support"))
from classdiff import ClassFile


def reader_tags(file, start, end):
    source = (ROOT / file).read_text().split("fn " + start + "(", 1)[1].split(end, 1)[0]
    arms = re.findall(r"^ {12}((?:[A-Z][A-Z0-9_]*|pk::|tag @ |\(|\)|\s*\|\s*)+) =>", source, re.M)
    return {tag for arm in arms for tag in re.findall(r"\b[A-Z][A-Z0-9_]+\b", arm)}


def tasty_tags(teq, path):
    text = subprocess.check_output([teq, "tasty", "--nodes", path], text=True, timeout=60)
    nodes = {}
    children = defaultdict(list)
    for line in text.splitlines():
        addr, parent, *fields = line.split("\t")
        if addr == "end":
            continue
        nodes[addr] = fields
        children[parent].append(addr)
    seen = set()

    def visit(addr):
        if addr in seen:
            return
        seen.add(addr)
        tag, *attrs = nodes[addr]
        if tag.upper() in ("SHAREDTYPE", "SHAREDTERM"):
            visit(next(a[5:] for a in attrs if a.startswith("addr=")))
        # The annotation application is a term tree alongside the annotated parameter type.
        parts = children[addr][:1] if tag.upper() in ("ANNOTATEDTYPE", "ANNOTATEDTPT") else children[addr]
        for child in parts:
            visit(child)

    for addr, (tag, *args) in nodes.items():
        if tag == "DEFDEF" and any(a.startswith('name=["SUPERACCESSOR"') for a in args):
            for param in children[addr]:
                if nodes[param][0] == "PARAM":
                    visit(children[param][0])
    return {nodes[a][0].upper() for a in seen}


def nat(stream):
    n = 0
    while True:
        b = stream.read(1)
        if not b:
            raise ValueError("truncated pickle")
        n = (n << 7) | (b[0] & 127)
        if b[0] < 128:
            return n


def pickle_table(path):
    cls = ClassFile(path.read_bytes())
    for name, fields in dict(cls.attributes)["RuntimeVisibleAnnotations"]:
        if name in ("Lscala/reflect/ScalaSignature;", "Lscala/reflect/ScalaLongSignature;"):
            value = dict(fields)["bytes"]
            strings = value[1] if value[0] == "[" else [value]
            encoded = b"".join(v[1][1].encode("utf-8", "surrogateescape") for v in strings)
            break
    else:
        raise ValueError(f"missing Scala signature in {path}")
    raw = bytearray()
    bits = acc = 0
    for byte in encoded.replace(b"\xc0\x80", b"\0"):
        acc |= ((byte - 1) & 127) << bits
        bits += 7
        if bits >= 8:
            raw.append(acc & 255)
            acc >>= 8
            bits -= 8
    stream = BytesIO(raw)
    version = nat(stream), nat(stream)
    if version != (5, 2):
        raise ValueError(f"unexpected pickle version {version}")
    table = []
    for _ in range(nat(stream)):
        tag = stream.read(1)[0]
        table.append((tag, stream.read(nat(stream))))
    return table


def pickle_tags(path):
    table = pickle_table(path)
    tags = set()
    visited = set()

    def refs(i):
        buf = BytesIO(table[i][1])
        while buf.tell() < len(buf.getbuffer()):
            yield nat(buf)

    def info(i):
        args = list(refs(i))
        return args[4] if 3 <= table[args[3]][0] <= 10 else args[3]

    members = defaultdict(list)
    for i, (tag, _) in enumerate(table):
        if 4 <= tag <= 8:
            name, owner, *_ = refs(i)
            members[owner].append(i)

    def visit(i):
        if i in visited:
            return
        visited.add(i)
        tag, _ = table[i]
        tags.add(tag)
        if tag in (4, 5, 8):
            visit(info(i))
        elif tag == 18:
            refined, *parents = refs(i)
            for member in members[refined]:
                visit(info(member))
            for parent in parents:
                visit(parent)
        elif tag in (14, 16, 17, 20, 21, 22, 46, 48):
            for arg in refs(i):
                visit(arg)
        elif tag == 42:
            args = list(refs(i))
            visit(args[1] if 3 <= table[args[0]][0] <= 10 else args[0])

    for i, (tag, _) in enumerate(table):
        if tag == 8 and list(refs(i))[2] & (1 << 28):
            t = info(i)
            while table[t][0] in (20, 21, 22):
                res, *params = refs(t)
                if table[t][0] in (20, 22):
                    for p in params:
                        visit(info(p))
                t = res
    names = (ROOT / "src/scala2/pickle.rs").read_text()
    return {n for n, v in re.findall(r"pub const (\w+): u8 = (\d+);", names) if int(v) in tags}


def audit(teq, pickle_classes, tasty_classes):
    readers = (
        ("pickle", reader_tags("src/scala2/transcode.rs", "ty_now", "\n    }\n"), pickle_classes,
         "Calls.class", pickle_tags),
        ("TASTy", reader_tags("src/tasty/tree.rs", "read_type_now", "\n    }\n"), tasty_classes,
         "Calls.tasty", lambda p: tasty_tags(teq, p)),
    )
    for reader, grammar, classes, filename, inspect in readers:
        if not grammar:
            raise ValueError(f"empty {reader} grammar")
        covered = defaultdict(list)
        paths = sorted(classes.glob(f"grid_*/{filename}"))
        if not paths:
            paths = sorted(classes.glob(f"*/producer/grid_*/{filename}"))
        if not paths:
            raise ValueError(f"no generated {filename} in {classes}")
        for path in paths:
            for tag in inspect(path) & grammar:
                covered[tag].append(path.parent.name.removeprefix("grid_"))
        for tag in sorted(grammar):
            print(reader, tag, ",".join(covered[tag]) or "HOLE", sep="\t")
