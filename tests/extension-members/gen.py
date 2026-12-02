#!/usr/bin/env python3
"""tests/extension-members/gen.py [<out dir>]: the table's cells from programs/ (default out/extension-members/cells).

Each programs/<id>/ is one program: its .scala files and sources.txt (where it came from: the three review passes of
the overridden-extension part, the design read of extensions as members, or prs's own cells). A cell is the program
with its entry (the `@main` method's or the `main` object's class). Each cell that is no macro program itself and lies
in one package also gets a macro twin, `<id>__twin`:
- the program's `println` and `print` write into a buffer;
- a macro runs the entry at compile time and returns the buffer;
- a use file prints what the macro returned.
So in the twin, teq's interpreter computes what the JavaScript and JVM products print.
Writes <out>/cells.tsv (for scalac/Multi.scala: id, cwd, files, flags) and <out>/manifest.json."""
import json, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "out" / "extension-members" / "cells"
PKG = re.compile(r"^\s*package\s+(?!object\b)([\w.]+)", re.M)


def code_of(text):
    """The text with its comments and string literals blanked (their newlines kept): an entry named in a comment or a
    string is no entry."""
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j])); i = j
        elif text.startswith('"""', i):
            j = text.find('"""', i + 3)
            j = n if j < 0 else j + 3
            out.append(re.sub(r"[^\n]", " ", text[i:j])); i = j
        elif text[i] == '"':
            j = i + 1
            while j < n and text[j] not in '"\n':
                j += 2 if text[j] == "\\" else 1
            out.append(" " * (min(j + 1, n) - i)); i = min(j + 1, n)
        else:
            out.append(text[i]); i += 1
    return "".join(out)


def entry_of(files):
    """(package, main class, call) of the one entry, or None: then the cell is VOID in run.py, named, never left out."""
    found = []
    for f in files:
        text = code_of(f.read_text())
        pkg = PKG.search(text)
        pkg = pkg.group(1) if pkg else ""
        for m in re.finditer(r"@main\s+def\s+(\w+)", text):
            found.append((pkg, m.group(1), f"{m.group(1)}()", f))
        for m in re.finditer(r"def\s+main\s*\(\s*\w+\s*:\s*Array\[String\]", text):
            objs = list(re.finditer(r"\bobject\s+(\w+)", text[: m.start()]))
            if objs:
                o = objs[-1].group(1)
                found.append((pkg, o, f"{o}.main(Array.empty[String])", f))
    return found[0] if len(found) == 1 else None


TWIN_OUT = """
object TwinOut:
  val sb = new StringBuilder
  def say(x: Any): Unit = { sb.append(String.valueOf(x)); sb.append('\\n') }
  def say(): Unit = { sb.append('\\n') }
  def put(x: Any): Unit = { sb.append(String.valueOf(x)) }
object TwinMac:
  inline def value: String = ${ impl }
  def impl(using scala.quoted.Quotes): scala.quoted.Expr[String] =
    TwinOut.sb.clear()
    CALL
    scala.quoted.Expr(TwinOut.sb.toString)
"""

if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
cells, tsv = {}, []
for d in sorted(x for x in (HERE / "programs").iterdir() if x.is_dir()):
    cid = d.name
    names = sorted(f.name for f in d.glob("*.scala"))
    c = {"sources": (d / "sources.txt").read_text().split(), "files": names,
         # a `descriptors` marker: the JVM classes' descriptors of the members the program declares, by javap, against
         # scalac's (run.py's leg `descriptors`)
         "descriptors": (d / "descriptors").exists()}
    cells[cid] = c
    cd = out / cid
    cd.mkdir()
    for n in names:
        shutil.copy(d / n, cd / n)
    files = [cd / n for n in names]
    e = entry_of(files)
    c["macro"] = any("scala.quoted" in f.read_text() for f in files)
    if e is None:
        c["entry"] = None
        continue
    pkg, cls, call, efile = e
    c["entry"] = f"{pkg}.{cls}" if pkg else cls
    tsv.append(f"{cid}\t{cd}\t{' '.join(names)}\t")
    pkgs = {m.group(1) for f in files for m in [PKG.search(f.read_text())] if m}
    if c["macro"] or len(pkgs) > 1 or (pkgs and pkgs != {pkg}):
        c["twin"] = None
        continue
    t = out / f"{cid}__twin"
    t.mkdir()
    for f in files:
        text = re.sub(r"(?<![\w.])println\(", "TwinOut.say(", f.read_text())
        text = re.sub(r"(?<![\w.])print\(", "TwinOut.put(", text)
        if f == efile:
            text = text.rstrip("\n") + "\n" + TWIN_OUT.replace("CALL", call)
        (t / f.name).write_text(text)
    (t / "TwinUse.scala").write_text((f"package {pkg}\n" if pkg else "") + "object TwinMain:\n  def main(args: Array[String]): Unit = print(TwinMac.value)\n")
    tfiles = names + ["TwinUse.scala"]
    c["twin"] = {"id": f"{cid}__twin", "files": tfiles, "entry": f"{pkg}.TwinMain" if pkg else "TwinMain"}
    tsv.append(f"{cid}__twin\t{t}\t{' '.join(tfiles)}\t")
(out / "cells.tsv").write_text("\n".join(tsv) + "\n")
(out / "manifest.json").write_text(json.dumps(cells, indent=1))
print(f"cells {len(cells)}, with one entry {sum(1 for c in cells.values() if c['entry'])}, twins {sum(1 for c in cells.values() if c.get('twin'))}")
