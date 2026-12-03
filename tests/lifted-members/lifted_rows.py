"""What lifting leaves in a build's class files, as rows, by one recogniser run alike on scalac's build and on this
compiler's (its class files and its pickles, `Members.scala`'s lines).

THE RECOGNISER (a fact, not a name where a fact exists). The pickle is written before lifting (dotty's Pickler runs
before LambdaLift), so a method a class file holds that its class's pickle does not declare was added after the
pickler. Of those, each family another step adds is told apart, and what is left is lifting's (row a):
- a bridge: by its flag (ACC_BRIDGE);
- a mixin forwarder: by its body, as the forwarders' table reads it (its first call `invokestatic T.<name>$`, or
  `invokespecial` of `<name>` on an interface);
- the JVM's class initialiser `<clinit>`: by the JVM's own name for it (JVMS 2.9.2);
- a trait's `$init$` and static helper `<m>$` of a member `m` its pickle declares, in an interface: by the pickled
  member it is made from;
- a mirror class's static forwarder: a static method of a class whose companion module's pickle declares it;
- a setter `<x>_$eq` of a var `x` its pickle declares (Getters): by the pickled member;
- a member lazy val's initialiser `<x>$lzyINIT<n>` of a lazy val `x` its pickle declares (LazyVals 360): by the
  pickled member;
- a private member another class reaches, its name expanded `<C>$$<m>` (ExpandPrivate's `ensureNotPrivate`): by the
  pickled member `m`;
- FAMILIES TOLD BY A NAME's SPELLING, because the class file keeps no fact of them and no pickle declares them (each
  is added after the pickler and its name kind is all that marks it): `$deserializeLambda$` (the back end's,
  BCodeHelpers), `<m>$extension` (ExtensionMethods), an outer accessor `<C>$$$outer` (ExplicitOuter; row d),
  `protected$<m>` (ProtectedAccessors), `<T>$_setter_$<x>_$eq` (Mixin's trait setters).
A class no pickle holds is lifting's when its class file says it is local or anonymous (an `EnclosingMethod`
attribute, JVMS 4.7.7: row b); any other class no pickle holds is a row of its own (`unpickled class`).
Row c: a private member its pickle declares that the class file holds under an expanded name `<C>$$<m>` or without
ACC_PRIVATE (ExpandPrivate's `ensureNotPrivate`: a private member reached from another class), its name and flags. Row d: an outer field `$outer` and an outer accessor of each class file."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "support"))
import class_file_rows  # noqa: E402

ACC_PRIVATE, ACC_STATIC, ACC_BRIDGE, ACC_INTERFACE = 0x0002, 0x0008, 0x0040, 0x0200
SPELLED = (("$deserializeLambda$", "eq"), ("$extension", "suffix"), ("$$$outer", "suffix"), ("protected$", "prefix"),
           ("$_setter_$", "infix"))


def pickled(lines):
    """({class: {member: flags}}, {class: kind}) from Members.scala's lines."""
    members, kinds = {}, {}
    for line in lines:
        f = line.rstrip("\n").split("\t")
        if f[0] == "class" and len(f) == 3:
            kinds[f[1]] = f[2]
            members.setdefault(f[1], {})
        elif f[0] == "member" and len(f) == 4:
            members.setdefault(f[1], {})[f[2]] = set(x for x in f[3].split(",") if x)
        elif f[0] in ("class", "member"):
            raise ValueError(f"a malformed line of the pickle reader: {line[:120]!r}")
    return members, kinds


def first_call(refs):
    for r in refs or ():
        if r[0] in ("invokevirtual", "invokespecial", "invokestatic", "invokeinterface"):
            return r[0][6:], r[1], r[2], r[4]
    return None


def spelled(name):
    for text, how in SPELLED:
        if (how == "eq" and name == text) or (how == "suffix" and name.endswith(text)) or \
           (how == "prefix" and name.startswith(text)) or (how == "infix" and text in name):
            return text
    return None


def family(cls_rows, name, access, refs, members, kinds):
    """Which family a method of a class (its rows by tests/support/class_file_rows.py) is, by the recogniser above;
    `lifted` for lifting's."""
    cls = cls_rows["name"]
    own = members.get(cls, {})
    if name in own:
        return "member"
    if access & ACC_BRIDGE:
        return "bridge"
    if name == "<clinit>":
        return "class initialiser"
    call = first_call(refs)
    if call and ((call[0] == "static" and call[2] == name + "$") or (call[0] == "special" and call[2] == name and call[3] and call[1] != cls)):
        return "mixin forwarder"
    if int(cls_rows["access"], 16) & ACC_INTERFACE and access & ACC_STATIC and (name == "$init$" or (name.endswith("$") and name[:-1] in own)):
        return "trait helper"
    if access & ACC_STATIC and not cls.endswith("$") and name in members.get(cls + "$", {}):
        return "mirror forwarder"
    if name.endswith("_$eq") and name[:-4] in own:
        return "setter"
    if "$lzyINIT" in name and name.split("$lzyINIT")[0] in own:
        return "lazy initialiser"
    if "$$" in name and name.rsplit("$$", 1)[1] in own:
        return "expanded member"
    s = spelled(name)
    if s:
        return f"spelled {s}"
    if cls not in kinds:
        return "unpickled class"
    return "lifted"


def read_build(blobs, pickle_lines):
    """Rows (a) to (d) and the family counts of a build: `blobs` {binary name of a class: its bytes}, each read by
    the one reader (tests/support/class_file_rows.py)."""
    return view({cls: class_file_rows.read_class(blobs[cls]) for cls in blobs}, pickle_lines)


def view(classes, pickle_lines):
    """Rows (a) to (d) and the family counts over the one reader's rows of a build's classes."""
    members, kinds = pickled(pickle_lines)
    rows, families = [], {}
    for cls in sorted(classes):
        c = classes[cls]
        attrs = c["attributes"]
        local = "EnclosingMethod" in attrs
        if cls not in kinds and local:
            em = attrs["EnclosingMethod"]
            inner = [e for e in attrs.get("InnerClasses", ()) if e[0] == cls]
            rows.append({"kind": "b", "class": cls,
                         "ctors": sorted(k[len("<init>"):] for k in c["methods"] if k.startswith("<init>(")),
                         "fields": sorted([k.split(":", 1)[0], k.split(":", 1)[1], f["access"]] for k, f in c["fields"].items()),
                         "enclosing": [em[0], em[1][0] + em[1][1] if em[1] else None],
                         "inner": [[e[1], e[2], e[3]] for e in inner]})
        for key, m in sorted(c["methods"].items(), key=lambda kv: kv[1]["place"]):
            name, desc = key[:key.index("(")], key[key.index("("):]
            access = int(m["access"], 16)
            fam = "local class member" if (cls not in kinds and local) else family(c, name, access, m["refs"], members, kinds)
            families[fam] = families.get(fam, 0) + 1
            if fam == "lifted":
                rows.append({"kind": "a", "class": cls, "name": name, "desc": desc, "access": m["access"],
                             "static": bool(access & ACC_STATIC), "place": m["place"], "line": m["line"]})
            if fam == "spelled $$$outer":
                rows.append({"kind": "d", "class": cls, "member": name + desc, "access": m["access"]})
        for k, f in c["fields"].items():
            if k.split(":", 1)[0] == "$outer":
                rows.append({"kind": "d", "class": cls, "member": k, "access": f["access"]})
        for mem, fl in members.get(cls, {}).items():
            if "private" in fl and mem != "<init>":
                found = [(k[:k.index("(")], int(m["access"], 16)) for k, m in c["methods"].items()
                         if k[:k.index("(")] == mem or k[:k.index("(")].endswith("$$" + mem)]
                if any(n != mem or not a & ACC_PRIVATE for n, a in found):
                    rows.append({"kind": "c", "class": cls, "member": mem, "as": sorted({(n, f"{x:#06x}") for n, x in found})})
    return rows, families


def key(row):
    k = row["kind"]
    if k == "a":
        return (k, row["class"], row["name"], row["desc"])
    if k == "b":
        return (k, row["class"])
    return (k, row["class"], row["member"])
