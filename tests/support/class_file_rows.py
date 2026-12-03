#!/usr/bin/env python3
"""tests/support/class_file_rows.py <class file or directory>...: a class file read whole into rows (JSON on stdout).

The bytes are parsed by `classdiff.ClassFile` (the constant pool resolved, every attribute of a known kind decoded,
the code instruction by instruction); this module is what is kept of that parse, as plain values:

- THE CLASS: its binary name, its version (major, minor), its exact access flags (the u2), its superclass, its interfaces in order, and its
  attributes by name: `InnerClasses` (each entry: inner, outer, name, flags), `EnclosingMethod`, `Signature`,
  `SourceFile`, `NestHost`, `NestMembers`, `PermittedSubclasses`, `Record` (each component with its attributes), the
  annotations visible and invisible with their values, `BootstrapMethods` (each: the handle's kind, owner, name,
  descriptor and interface bit, and its static arguments), and the presence of the Scala and TASTy attributes
  (`Scala`, `ScalaSig`, `TASTY`, `ScalaInlineInfo`: present, their bytes not compared).
- EACH FIELD, by name and descriptor: its exact flags and its attributes (`ConstantValue`, `Signature`, the
  annotations, `Synthetic`, `Deprecated`).
- EACH METHOD, by name and descriptor: its exact flags, its place among the class's methods, its attributes other
  than `Code` (`Exceptions`, `Signature`, `MethodParameters`, the annotations and the parameters' annotations,
  `AnnotationDefault`, `Synthetic`, `Deprecated`) and, from its code, the ordered list of what it refers to: each call
  (the opcode, owner, name, descriptor, the interface bit), each field access, each type operation (`new`,
  `checkcast`, `instanceof`, `anewarray`, `newarray`, `multianewarray`) and each `invokedynamic` site (its name and
  descriptor and the bootstrap it names, with the handle's kind and the static arguments) and each `ldc` of a class,
  a method handle, a method type or a dynamic constant; beside them the exception table's catch types in its order
  (`any` for a finally). Loads, stores, jumps and numeric and string constants are not rows. Beside them, the source line its code starts at (`line`), which no comparison reads.

An attribute of a kind this module does not read is a row `["cannot read", <length>]` under its name, and the
class's `unread` lists it: nothing is dropped silently.

A BUILD's classes are linked before they are read (`read_linked`): one JVM a build, every class loaded by
`Class.forName(name, false, loader)`, which does not initialise it, and linked by `getDeclaredFields`, which links the
class (and so verifies it: the application class loader's classes are verified) before it reflects on it. A class
that does not link is named with the JVM's error; one that needs a class the build and its class path do not give
(`NoClassDefFoundError`) is named apart, as `missing`. Either is a fault of the build, never a row."""
import atexit
import json
import re
import shutil
import struct
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from classdiff import ClassFile, Reader  # noqa: E402

HANDLE_KINDS = {1: "REF_getField", 2: "REF_getStatic", 3: "REF_putField", 4: "REF_putStatic", 5: "REF_invokeVirtual",
                6: "REF_invokeStatic", 7: "REF_invokeSpecial", 8: "REF_newInvokeSpecial", 9: "REF_invokeInterface"}
INVOKES = {0xB6: "invokevirtual", 0xB7: "invokespecial", 0xB8: "invokestatic", 0xB9: "invokeinterface"}
FIELD_OPS = {0xB2: "getstatic", 0xB3: "putstatic", 0xB4: "getfield", 0xB5: "putfield"}
TYPE_OPS = {0xBB: "new", 0xBD: "anewarray", 0xC0: "checkcast", 0xC1: "instanceof"}
NEWARRAY = {4: "Z", 5: "C", 6: "F", 7: "D", 8: "B", 9: "S", 10: "I", 11: "J"}
PRESENCE = ("Scala", "ScalaSig", "TASTY", "ScalaInlineInfo")
CLASS_ATTRS = {"InnerClasses", "EnclosingMethod", "Signature", "SourceFile", "NestHost", "NestMembers",
               "PermittedSubclasses", "Record", "RuntimeVisibleAnnotations", "RuntimeInvisibleAnnotations",
               "BootstrapMethods", "Synthetic", "Deprecated", *PRESENCE}
FIELD_ATTRS = {"ConstantValue", "Signature", "RuntimeVisibleAnnotations", "RuntimeInvisibleAnnotations", "Synthetic",
               "Deprecated"}
METHOD_ATTRS = {"Code", "Exceptions", "Signature", "MethodParameters", "RuntimeVisibleAnnotations",
                "RuntimeInvisibleAnnotations", "RuntimeVisibleParameterAnnotations",
                "RuntimeInvisibleParameterAnnotations", "AnnotationDefault", "Synthetic", "Deprecated"}
CODE_ATTRS = {"LineNumberTable", "LocalVariableTable", "LocalVariableTypeTable", "StackMapTable"}


def constant(c):
    """A resolved constant as a plain value: numbers by value (floating ones by their bits), references by what they
    name."""
    kind = c[0]
    if kind == "int":
        return ["int", struct.unpack(">i", bytes.fromhex(c[1]))[0]]
    if kind == "long":
        return ["long", struct.unpack(">q", bytes.fromhex(c[1]))[0]]
    if kind in ("float", "double"):
        return [kind, c[1]]
    if kind in ("utf8", "string", "class", "methodtype", "module", "package"):
        return [kind, c[1]]
    if kind in ("field", "method", "imethod"):
        return [kind, c[1][1], c[2][1], c[2][2]]
    if kind == "handle":
        ref = c[2]
        return ["handle", HANDLE_KINDS[c[1]], ref[1][1], ref[2][1], ref[2][2], ref[0] == "imethod"]
    if kind in ("dynamic", "indy"):
        return [kind, c[2][1], c[2][2], bootstrap(c[1])]
    raise ValueError(f"a constant of kind {kind}")


def bootstrap(b):
    handle, args = b
    return {"handle": constant(handle), "arguments": [constant(a) for a in args]}


def element(e):
    tag = e[0]
    if tag in "BCDFIJSZs":
        return [tag, constant(e[1])]
    if tag == "e":
        return [tag, e[1], e[2]]
    if tag == "c":
        return [tag, e[1]]
    if tag == "@":
        return [tag, annotation(e[1])]
    return [tag, [element(x) for x in e[1]]]


def annotation(a):
    return [a[0], [[name, element(v)] for name, v in a[1]]]


def record_components(cf, hexdata):
    r = Reader(bytes.fromhex(hexdata))
    out = []
    for _ in range(r.u2()):
        name, desc = cf.utf8(r.u2()), cf.utf8(r.u2())
        raw = [(cf.utf8(r.u2()), r.take(r.u4())) for _ in range(r.u2())]
        out.append([name, desc, attributes(cf, cf.attrs(raw), FIELD_ATTRS, [])])
    if not r.done():
        raise ValueError("Record: bytes left unread")
    return out


def attribute(cf, name, value):
    if name in PRESENCE:
        return "present"
    if name in ("SourceFile", "Signature"):
        return value
    if name in ("NestHost",):
        return value[1]
    if name in ("NestMembers", "PermittedSubclasses", "Exceptions"):
        return [c[1] for c in value]
    if name == "ConstantValue":
        return constant(value)
    if name == "InnerClasses":
        return [[i[1] if i else None, o[1] if o else None, n[1] if n else None, f"{f:#06x}"] for i, o, n, f in value]
    if name == "EnclosingMethod":
        return [value[0][1], [value[1][1], value[1][2]] if value[1] else None]
    if name == "BootstrapMethods":
        return [bootstrap(b) for b in value]
    if name == "Record":
        return record_components(cf, value[1])
    if name == "MethodParameters":
        return [[n[1] if n else None, f"{f:#06x}"] for n, f in value]
    if name in ("RuntimeVisibleAnnotations", "RuntimeInvisibleAnnotations"):
        return [annotation(a) for a in value]
    if name in ("RuntimeVisibleParameterAnnotations", "RuntimeInvisibleParameterAnnotations"):
        return [[annotation(a) for a in p] for p in value]
    if name == "AnnotationDefault":
        return element(value)
    if name in ("Synthetic", "Deprecated"):
        return "present"
    raise ValueError(name)


def attributes(cf, attrs, known, unread):
    out = {}
    for name, value in attrs:
        if name == "Code":
            continue
        if name in out:
            raise ValueError(f"the attribute {name} twice")
        if name not in known:
            size = len(bytes.fromhex(value[1])) if isinstance(value, tuple) and value[:1] == ("bytes",) else None
            out[name] = ["cannot read", size]
            unread.append(name)
        else:
            out[name] = attribute(cf, name, value)
    return out


def references(code):
    """What a method's code refers to, in the code's order."""
    out = []
    for ins in code[2]:
        op = ins[1]
        if op in INVOKES:
            ref = ins[2]
            out.append([INVOKES[op], ref[1][1], ref[2][1], ref[2][2], ref[0] == "imethod"])
        elif op in FIELD_OPS:
            ref = ins[2]
            out.append([FIELD_OPS[op], ref[1][1], ref[2][1], ref[2][2]])
        elif op in TYPE_OPS:
            out.append([TYPE_OPS[op], ins[2][1]])
        elif op == 0xC5:
            out.append(["multianewarray", ins[2][1], ins[3]])
        elif op == 0xBC:
            out.append(["newarray", NEWARRAY[int(ins[2], 16)]])
        elif op == 0xBA:
            indy = ins[2]
            out.append(["invokedynamic", indy[2][1], indy[2][2], bootstrap(indy[1])])
        elif op in (0x12, 0x13, 0x14) and ins[2][0] in ("class", "handle", "methodtype", "dynamic"):
            out.append(["ldc", constant(ins[2])])
    return out


def handlers(code):
    """The exception table's catch types in the table's order (its handlers' priority); `any` for a finally."""
    return [entry[3][1] if entry[3] else "any" for entry in code[3]]


def again(key, seen):
    """A member's key; a second member of one name and descriptor (a class file the JVM refuses to load, JVMS
    4.6) is kept under `<key> (again <n>)`, never dropped."""
    n, k = 1, key
    while k in seen:
        n += 1
        k = f"{key} (again {n})"
    return k


def first_line(code):
    """The source line of the code's first entry in its LineNumberTable (kept for a reader that places a method by
    its line; no comparison reads it)."""
    table = dict(code[4]).get("LineNumberTable") if code else None
    return min(table, key=lambda e: e[0])[1] if table else None


def read_class(data):
    """The rows of one class file's bytes."""
    cf = ClassFile(data)
    unread = []
    cls = {"name": cf.this[1], "version": list(cf.version[::-1]), "access": f"{cf.access:#06x}",
           "super": cf.super[1] if cf.super else None,
           "interfaces": [i[1] for i in cf.interfaces],
           "attributes": attributes(cf, cf.attributes, CLASS_ATTRS, unread), "fields": {}, "methods": {}}
    for access, name, desc, attrs in cf.fields:
        key = again(f"{name}:{desc}", cls["fields"])
        cls["fields"][key] = {"access": f"{access:#06x}", "attributes": attributes(cf, attrs, FIELD_ATTRS, unread)}
    for place, (access, name, desc, attrs) in enumerate(cf.methods):
        key = again(name + desc, cls["methods"])
        code = dict(attrs).get("Code")
        if code:
            for n, _ in code[4]:
                if n not in CODE_ATTRS:
                    unread.append(f"Code.{n}")
        cls["methods"][key] = {"access": f"{access:#06x}", "place": place,
                               "attributes": attributes(cf, attrs, METHOD_ATTRS, unread),
                               "refs": references(code) if code else None,
                               "catches": handlers(code) if code else None, "line": first_line(code)}
    cls["unread"] = sorted(set(unread))
    return cls


LINKER = r"""package classlinks;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

public final class Links {
  public static void main(String[] args) throws Exception {
    ClassLoader loader = ClassLoader.getSystemClassLoader();
    List<String> names = Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8);
    for (int i = 0; i < names.size(); i++) {
      try {
        Class.forName(names.get(i), false, loader).getDeclaredFields();
        System.out.println("linked\t" + i);
      } catch (Throwable t) {
        String kind = t instanceof NoClassDefFoundError ? "missing" : "failed";
        String message = String.valueOf(t.getMessage()).split("\n", 2)[0];
        System.out.println(kind + "\t" + i + "\t" + t.getClass().getName() + "\t" + message);
      }
    }
    System.out.println("end");
  }
}
"""
LINK_LIMIT = 120
_LINKER = {}
_LINKER_LOCK = threading.Lock()


class LinkerFailure(RuntimeError):
    """The linking JVM did not end as its protocol says (a tool's failure, not the build's)."""


class Unlinked(Exception):
    """Classes of a build that do not link: `faults`, each `[class, kind, the JVM's first line]` (`unlinked`)."""

    def __init__(self, faults):
        super().__init__("; ".join(shown(f) for f in faults))
        self.faults = faults


ADDRESS = re.compile(r"(0x[0-9a-f]{6,}|@[0-9a-f]{5,8}\b)")


def shown(fault):
    return f"{fault[0]}: {fault[1]}: {fault[2]}"


def linker():
    """The linking program's classes, compiled once a process into a directory of its own (removed at the process's
    exit)."""
    import jvm
    import program_observation as po
    with _LINKER_LOCK:
        if "dir" not in _LINKER:
            d = Path(tempfile.mkdtemp(prefix="class-links."))
            atexit.register(shutil.rmtree, d, True)
            (d / "Links.java").write_text(LINKER)
            status, timed_out, out, err = po.bounded(jvm.javac("-d", str(d / "classes"), str(d / "Links.java")), LINK_LIMIT)
            if status != 0 or timed_out:
                raise LinkerFailure(f"javac of the linking program ended {status}: {err.decode('utf-8', 'replace')[-400:]}")
            _LINKER["dir"] = d / "classes"
        return _LINKER["dir"]


def unlinked(classes_dir, names, classpath=()):
    """The faults of the classes `names` (binary names, `/`-separated) of a build in `classes_dir`, each loaded and
    linked in one JVM over `classes_dir`, then `classpath`: `[name, "does not link" | "missing a class", "<the
    error's class>: <its message's first line>"]`, an address in it masked (it differs from run to run). The names
    reach the JVM in a file of UTF-8 and come back by their place in it."""
    if not names:
        return []
    import jvm
    import program_observation as po
    cp = ":".join([str(classes_dir), *map(str, classpath), str(linker())])
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", prefix="names.", suffix=".txt", dir=linker().parent,
                                     delete=False) as listing:
        listing.write("".join(n.replace("/", ".") + "\n" for n in names))
    try:
        status, timed_out, out, err = po.bounded(jvm.java("-cp", cp, "classlinks.Links", listing.name), LINK_LIMIT)
    finally:
        Path(listing.name).unlink()
    lines = out.decode("utf-8", "replace").splitlines()
    if timed_out or status != 0 or lines[-1:] != ["end"] or len(lines) != len(names) + 1:
        raise LinkerFailure(f"the linking JVM ended {'at its bound' if timed_out else status} after {len(lines)} lines: "
                            f"{err.decode('utf-8', 'replace')[-400:]}")
    faults = []
    for i, (name, line) in enumerate(zip(names, lines)):
        f = line.split("\t")
        if f == ["linked", str(i)]:
            continue
        if len(f) != 4 or f[0] not in ("failed", "missing") or f[1] != str(i):
            raise LinkerFailure(f"the linking JVM printed {line[:200]!r} for {name}")
        faults.append([name, "missing a class" if f[0] == "missing" else "does not link",
                       ADDRESS.sub("<address>", f"{f[2]}: {f[3]}")[:300]])
    return faults


def read_linked(classes_dir, rels, classpath=()):
    """{binary name: rows} of a build's class files `rels` (paths relative to `classes_dir`), each checked against the
    name it gives itself, after every one of them links (`Unlinked` where one does not)."""
    faults = unlinked(classes_dir, [rel[:-len(".class")] for rel in rels], classpath)
    if faults:
        raise Unlinked(faults)
    out = {}
    for rel in rels:
        rows = read_class((Path(classes_dir) / rel).read_bytes())
        if rows["name"] != rel[:-len(".class")]:
            raise ValueError(f"{rel} names itself {rows['name']}")
        out[rows["name"]] = rows
    return out


def read_tree(root):
    """{binary name: rows} of every class file under `root` (a directory), each by its path's name, checked
    against the name the class file gives itself."""
    out = {}
    root = Path(root)
    for p in sorted(root.rglob("*.class")):
        rel = str(p.relative_to(root))[:-len(".class")]
        rows = read_class(p.read_bytes())
        if rows["name"] != rel:
            raise ValueError(f"{rel}.class names itself {rows['name']}")
        out[rel] = rows
    return out


if __name__ == "__main__":
    result = {}
    for a in sys.argv[1:]:
        p = Path(a)
        result.update(read_tree(p) if p.is_dir() else {p.stem: read_class(p.read_bytes())})
    print(json.dumps(result, indent=1, sort_keys=True))
