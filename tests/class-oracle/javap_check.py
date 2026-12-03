"""The one reader held to javap: for each class file of a directory, what `javap -p -s -v -c` shows of it against
the reader's rows (tests/support/class_file_rows.py): the class's flags; each field's and method's name, descriptor
and exact flags, the methods in their order; the number of `InnerClasses` entries and `EnclosingMethod`'s presence;
every method handle of `BootstrapMethods` (kind, owner, name, descriptor) in order; and, a method each in order, the
constant behind each `ldc` of a class, a method handle, a method type or a dynamic constant (javap's constant pool
entry as it prints it after the instruction; a dynamic constant's bootstrap through `BootstrapMethods`) and the
`Exception table`'s catch types in the table's order (`any` for a finally). javap reads the bytes by the JDK's own
reader: a row the one reader gets wrong is a difference here.

  javap_check.py <classes dir>... [--only <binary name>...]   prints a line per difference and `javap check: <n>
                                                    classes, <d> differing, ldc <l>, catches <k>`; exit 1 on any
                                                    difference
  javap_check.py --planted <dir>                    the same over class_bytes.py's class and each of its plants, each
                                                    written to <dir> (every ldc kind and catch row read by javap)"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "support"))
sys.path.insert(0, str(HERE.parents[0] / "lifted-members"))
import class_file_rows  # noqa: E402
import jvm  # noqa: E402
import scalac_side as sc  # noqa: E402

FLAGS = re.compile(r"^\s+flags: \((0x[0-9a-f]{4})\)")
LDC = re.compile(r"^\s+\d+: ldc(?:_w|2_w)?\s+#\d+\s+// (class|MethodHandle|MethodType|Dynamic) (.*)$")
CATCH = re.compile(r"^\s+\d+\s+\d+\s+\d+\s+(?:Class (\S+)|(any))\s*$")
BSM = re.compile(r"^  (\d+): #\d+ (REF_\w+ \S+)$")
HANDLE = re.compile(r"(REF_\w+) (\S+?)\.(\"?[^:\"]+\"?|<init>):(\S+)")


def javap(path):
    code, out, err = sc.bounded(jvm.javap("-p", "-s", "-v", "-c", str(path)), 120)
    if code != 0:
        raise RuntimeError(f"javap ended {code}: {err[-300:]}")
    return out


def parse(text):
    lines = text.splitlines()
    out = {"methods": [], "fields": [], "inner": 0, "enclosing": False, "handles": [], "flags": None, "ldc": [],
           "catches": []}
    bsms = {}
    section = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if out["flags"] is None and FLAGS.match(line) and not line.startswith("    "):
            out["flags"] = FLAGS.match(line).group(1)
        if re.match(r"^  \S.*;$", line) and i + 2 < len(lines) and lines[i + 1].startswith("    descriptor: "):
            desc = lines[i + 1].split(": ", 1)[1]
            m = FLAGS.match(lines[i + 2])
            decl = line.strip()
            if decl.endswith("{};"):
                name = "<clinit>"
            elif "(" in decl:
                head = decl[:decl.index("(")].split()[-1]
                name = head.rsplit(".", 1)[-1] if desc.endswith(")V") and "." in head else head
            else:
                name = decl[:-1].split()[-1]
            kind = "methods" if desc.startswith("(") else "fields"
            out[kind].append([name, desc, m.group(1) if m else None])
            if kind == "methods":
                out["ldc"].append([])
                out["catches"].append([])
        if out["methods"] and LDC.match(line):
            k, v = LDC.match(line).groups()
            out["ldc"][-1].append([k, v.strip('"')])
        if out["methods"] and CATCH.match(line):
            g = CATCH.match(line)
            out["catches"][-1].append(g.group(1) or "any")
        if line.startswith("InnerClasses:"):
            section = "inner"
        elif line.startswith("BootstrapMethods:"):
            section = "bootstrap"
        elif line.startswith("EnclosingMethod:"):
            out["enclosing"] = True
            section = None
        elif re.match(r"^\S", line):
            section = None
        elif section == "inner" and line.startswith("  ") and "//" in line:
            out["inner"] += 1
        elif section == "bootstrap":
            if BSM.match(line):
                bsms[BSM.match(line).group(1)] = BSM.match(line).group(2)
            for h in HANDLE.finditer(line):
                out["handles"].append([h.group(1), h.group(2), h.group(3).strip('"'), h.group(4)])
        i += 1
    for ldcs in out["ldc"]:
        for e in ldcs:
            if e[0] == "Dynamic":
                index, rest = e[1][1:].split(":", 1)
                e[1] = f"{rest} {bsms.get(index)}"
    return out


def shown(constant):
    """A constant of an `ldc` row as javap prints it after the instruction."""
    kind = constant[0]
    if kind == "class":
        return ["class", constant[1]]
    if kind == "handle":
        return ["MethodHandle", f"{constant[1]} {constant[2]}.{constant[3]}:{constant[4]}"]
    if kind == "methodtype":
        return ["MethodType", constant[1]]
    h = constant[3]["handle"]
    return ["Dynamic", f"{constant[1]}:{constant[2]} {h[1]} {h[2]}.{h[3]}:{h[4]}"]


def from_rows(rows, simple):
    methods = sorted(rows["methods"].items(), key=lambda kv: kv[1]["place"])
    ms = []
    for key, m in methods:
        name, desc = key[:key.index("(")], key[key.index("("):]
        if name == "<init>":
            name = simple
        ms.append([name, desc, m["access"]])
    fs = sorted([k.split(":", 1)[0], k.split(":", 1)[1], f["access"]] for k, f in rows["fields"].items())
    handles = []
    for b in rows["attributes"].get("BootstrapMethods", []):
        for h in [b["handle"], *b["arguments"]]:
            if h[0] == "handle":
                handles.append([h[1], h[2], h[3], h[4]])
    ldc = [[shown(r[1]) for r in (m["refs"] or []) if r[0] == "ldc"] for _, m in methods]
    catches = [m["catches"] or [] for _, m in methods]
    return {"methods": ms, "fields": fs, "inner": len(rows["attributes"].get("InnerClasses", [])),
            "enclosing": "EnclosingMethod" in rows["attributes"], "handles": handles, "flags": rows["access"],
            "ldc": ldc, "catches": catches}


def check(classes_dir, names=(), seen=None):
    root = Path(classes_dir)
    diffs, n = [], 0
    for p in sorted(root.rglob("*.class")):
        rel = str(p.relative_to(root))[:-6]
        if names and rel not in names:
            continue
        n += 1
        rows = class_file_rows.read_class(p.read_bytes())
        simple = rel.rsplit("/", 1)[-1]
        mine = from_rows(rows, simple)
        theirs = parse(javap(p))
        theirs["fields"] = sorted(theirs["fields"])
        if seen is not None:
            seen["ldc"] += sum(map(len, mine["ldc"]))
            seen["catches"] += sum(map(len, mine["catches"]))
            seen["kinds"].update(e[0] for es in mine["ldc"] for e in es)
        for k in mine:
            if mine[k] != theirs[k]:
                diffs.append(f"{rel}: {k}: the reader {mine[k]}, javap {theirs[k]}")
    return n, diffs


def planted(d):
    """class_bytes.py's class and each plant, javap against the reader; each plant must read otherwise than the
    unplanted class, by the reader and by javap alike."""
    import class_bytes as cb
    lines, ok = [], True
    base = None
    for label, change in [("unplanted", {}), *cb.PLANTS.items()]:
        sub = Path(d) / label.replace(" ", "_").replace("'", "")
        sub.mkdir(parents=True, exist_ok=True)
        (sub / f"{cb.NAME}.class").write_bytes(cb.assembled(**change))
        n, diffs = check(sub)
        theirs = parse(javap(sub / f"{cb.NAME}.class"))
        got = (theirs["ldc"], theirs["catches"])
        if base is None:
            base = got
        moved = label == "unplanted" or got != base
        ok = ok and not diffs and moved
        lines.append(f"planted {label}: reader against javap {'equal' if not diffs else 'DIFFERING ' + '; '.join(diffs)}"
                     f"{'' if label == 'unplanted' else ', javap reads the plant ' + ('otherwise' if moved else 'THE SAME')}")
    return ok, lines


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    if sys.argv[1] == "--planted":
        ok, lines = planted(sys.argv[2])
        print("\n".join(lines))
        print(f"javap check of the planted class: {'all hold' if ok else 'FAILED'}")
        sys.exit(0 if ok else 1)
    args = sys.argv[1:]
    only = set(args[args.index("--only") + 1:]) if "--only" in args else set()
    dirs = args[:args.index("--only")] if "--only" in args else args
    seen = {"ldc": 0, "catches": 0, "kinds": Counter()}
    total, every = 0, []
    for d in dirs:
        n, diffs = check(d, only, seen)
        total += n
        every += diffs
    for d in every:
        print(d)
    print(f"javap check: {total} classes, {len(every)} differing, ldc {seen['ldc']} "
          f"({json.dumps(dict(seen['kinds']))}), catches {seen['catches']}")
    sys.exit(1 if every else 0)
