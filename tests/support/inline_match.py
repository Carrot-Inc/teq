"""Inline match reduction against scalac 3.8.4: each pattern kind over each scrutinee kind, on both of teq's reduction
paths, and the design read's own programs, judged by program_table.py's fail-closed rules.

THE TABLE's 608 CELLS: 16 pattern kinds x 19 scrutinee kinds x 2 paths. On the path `sub`, `f` is a program's own inline
method, the substitution path. On `ret`, `g` is the same match behind a guarded summonFrom, a held form that falls back
to the retype path. One program per pattern kind; each cell's object is its own, so that no initialization is shared.
A cell prints its result and its trace.

THE READ's PROGRAMS (tests/inline-match/programs/<name>/, each as the read wrote it) are cells outside the 608, each judged
by its whole output. The workers' programs are cells again at 8 workers (`<name>@8`).

INLINE_MATCH_ONLY, a comma-separated list of the cells' words (a pattern, a scrutinee, a program's name), measures the
cells that hold one of them: a Step 0's slice, never the suite's check."""
import os
from pathlib import Path

import program_table

PATTERNS = [
    ("lit_int", "1"), ("lit_long", "1L"), ("lit_char", "'a'"), ("lit_string", '"s"'), ("lit_true", "true"),
    ("lit_double", "1.0"), ("type_int", "_: Int"), ("type_long", "_: Long"), ("type_string", "_: String"),
    ("type_anyref", "_: AnyRef"), ("stable", "`stable`"), ("null", "null"), ("some", "Some(_)"),
    ("tuple", "(_, _)"), ("alt", "1 | 2"), ("guard", "n: Int if n > 0"),
]
# (key, expression; OBJ is replaced by the cell's own object)
SCRUTINEES = [
    ("int1", "1"), ("int2", "2"), ("long1", "1L"), ("char_a", "'a'"), ("str_s", '"s"'), ("true", "true"),
    ("double1", "1.0"), ("neg1", "-1"), ("val_int", "vInt"), ("inline_val", "ivInt"), ("ascribed", "(1: Any)"),
    ("null", "null"), ("null_val", "vNull"), ("some1", "Some(1)"), ("tuple", '(1, "s")'), ("stable", "stable"),
    ("other_c", "new C"), ("object", "OBJ"), ("effect", '{ R.trace += "e"; 1 }'),
]
PATHS = ("sub", "ret")
WORKERS = ("workers_array", "workers_tolist", "workers_valueof")

PRELUDE = """import scala.compiletime.{summonFrom, constValue}
class C
val stable = new C
val vInt: Int = 1
inline val ivInt = 1
val vNull: Null = null
"""

HERE = Path(__file__).resolve().parent
PROGRAMS = HERE.parent / "inline-match" / "programs"


def key(pname, sname, path):
    return f"{pname} {sname} {path}"


def defs(pname, pat):
    f = (f"inline def f_{pname}(inline x: Any): String = inline x match\n"
         f"  case {pat} => \"hit\"\n  case _ => \"miss\"\n")
    g = (f"inline def g_{pname}(inline x: Any): String =\n"
         "  summonFrom {\n    case x: ValueOf[t] if constValue[t] == 0 => ()\n    case _ => ()\n  }\n"
         f"  inline x match\n    case {pat} => \"hit\"\n    case _ => \"miss\"\n")
    return f + g


def table_source(pname, pat, names):
    """One pattern's program over the cells `names`; each cell owns the lines of its own call."""
    scrutinees = dict(SCRUTINEES)
    head = PRELUDE + defs(pname, pat)
    objs, body, calls = [], [], []
    for name in names:
        _, sname, path = name.split(" ")
        expr = scrutinees[sname]
        if "OBJ" in expr:
            obj = f"O_{pname}_{sname}_{path}"
            objs.append(f'object {obj}:\n  R.trace += "{obj}"\n')
            expr = expr.replace("OBJ", obj)
        fn = ("f_" if path == "sub" else "g_") + pname
        calls.append((name, len(body)))
        body += ["    R.trace.clear()",
                 f'    try println("{name}\\t" + {fn}({expr}) + " / " + R.trace.mkString(","))',
                 f'    catch case e: Throwable => println("{name}\\tTHREW " + e.getClass.getName)']
    top = head + "".join(objs) + ("object R:\n  val trace = scala.collection.mutable.ArrayBuffer[String]()\n"
                                  "  def main(args: Array[String]): Unit =\n")
    first = top.count("\n") + 1
    owners = {}
    for name, at in calls:
        for i in range(3):
            owners["R.scala", first + at + i] = name
    return program_table.Source({"R.scala": top + "\n".join(body) + "\n"}, owners, main="R")


def programs():
    """The read's programs: (cell, directory, workers)."""
    out = []
    for d in sorted(p for p in PROGRAMS.iterdir() if p.is_dir()):
        out.append((d.name, d, None))
        if d.name in WORKERS:
            out.append((d.name + "@8", d, 8))
    return out


def main_of(files):
    """The main object of a read's program: the object that holds `def main`, in its file's package."""
    import re
    for text in files.values():
        if "def main(" not in text:
            continue
        package = re.match(r"\s*package\s+([\w.]+)\s*$", text.split("\n", 1)[0])
        before = text[:text.index("def main(")]
        objects = re.findall(r"^object\s+(\w+)", before, re.M)
        if objects:
            return (package.group(1) + "." if package else "") + objects[-1]
    raise ValueError(f"no main object in {sorted(files)}")


def program_source(cell, directory):
    """A read's program, unchanged: one whole cell, which owns every line (a refusal anywhere in it is the cell's)."""
    files = {p.name: p.read_text() for p in sorted(directory.glob("*.scala"))}
    return program_table.Source(files, program_table.owning(cell, files), main=main_of(files), whole=True)


def groups(only=None):
    """[(group, cells, source, workers)]: one a pattern kind, one a read's program; INLINE_MATCH_ONLY's slice unless
    `only` is given (the empty string: every cell)."""
    out = []
    for pname, pat in PATTERNS:
        names = [key(pname, s, path) for s, _ in SCRUTINEES for path in PATHS]
        out.append((pname, names, lambda cells, pname=pname, pat=pat: table_source(pname, pat, cells), None))
    for name, directory, workers in programs():
        out.append((name, [name], lambda cells, directory=directory: program_source(cells[0], directory), workers))
    only = [w for w in (os.environ.get("INLINE_MATCH_ONLY", "") if only is None else only).split(",") if w]
    if only:
        out = [(g, [c for c in cells if any(w in c.replace("@", " ").split(" ") for w in only)], src, n)
               for g, cells, src, n in out]
        out = [g for g in out if g[1]]
    return out


def cells(only=None):
    return [c for _, cells, _, _ in groups(only) for c in cells]


def recorded(root, recording, expected, skipped):
    binary, library = os.environ["INLINE_MATCH_TEQ"], os.environ["INLINE_MATCH_LIBRARY"]
    yield from program_table.recorded(root, recording, expected, groups(), None, binary, library, label="inline-match")


def selftest(root):
    program_table.selftest(Path(root), "inline-match")
    names = [key("guard", "val_int", "sub"), key("guard", "object", "ret")]
    src = table_source("guard", "n: Int if n > 0", names)
    text = src.files["R.scala"].splitlines()
    for (_, line), name in src.owners.items():
        if name not in text[line - 1] and "R.trace.clear()" not in text[line - 1] and "catch" not in text[line - 1]:
            raise ValueError(f"inline-match selftest: line {line} is not {name}'s: {text[line - 1]}")
    assert "object O_guard_object_ret:" in src.files["R.scala"] and "g_guard(O_guard_object_ret)" in src.files["R.scala"]
    every = cells("")
    if len(every) != 608 + len(programs()) or len(set(every)) != len(every):
        raise ValueError(f"inline-match selftest: {len(every)} cells, {len(set(every))} names")
    print(f"inline-match selftest: the owners hold each cell's own call; {len(every)} cells, each named once")
