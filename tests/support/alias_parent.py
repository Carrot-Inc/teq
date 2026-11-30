"""Generate anonymous parent cases. From the repository root, run

  cells=out/alias-parents
  python3 tests/support/alias_parent.py cells "$cells"
  . tests/support/jars.sh
  scala-cli run tests/support/scalac_cells.scala -S 3.8.4 --server=false -q -- \
    "$cells" "$cells/classes" "$(jar_of scala-library)" --whole
  python3 tests/support/alias_parent.py write "$cells"

check compares the installed cases with the recorded oracle. With a cells directory
it also verifies those sources and the live oracle, including the located refusals.
Use a fresh cells directory for each oracle run (scalac_cells appends its rows).
"""
import argparse
from itertools import product
from pathlib import Path

PREFIX = "alias_parent_"
CLASSES = {
    "queue": ("java.util.concurrent.ArrayBlockingQueue", "", "q.remainingCapacity()"),
    "visitor": ("java.nio.file.SimpleFileVisitor", "", "q != null"),
    "overloaded": ("C", """class C[T](a: Int, b: Int):
  def this(a: Int) = this(a, 3)
  def value: Int = 100 * a + b
""", "q.value"),
    "default": ("C", """class C[T](a: Int = 5, b: Int = 3):
  def value: Int = 100 * a + b
""", "q.value"),
}
TRAIT = "trait Parent[T]:\n  def inherited: Int = 19\n"
ALIASES = ("direct", "generic", "fixed", "chain", "prefix")
RECORD = Path(__file__).with_suffix(".tsv")
BODIES = {"member": " { def marker: Int = 1 }", "empty": " {}", "plain": ""}


def alias(form, parent):
    return {
        "direct": ("", f"{parent}[String]"),
        "generic": (f"type Q[T] = {parent}[T]\n", "Q[String]"),
        "fixed": (f"type Q = {parent}[String]\n", "Q"),
        "chain": (f"type R[T] = {parent}[T]\ntype Q[T] = R[T]\n", "Q[String]"),
        "prefix": (f"object Types:\n  type Q[T] = {parent}[T]\n", "Types.Q[String]"),
    }[form]


def filtered_first_cells():
    first_parents = {"anyref": "AnyRef", "object": "Object", "any": "Any", "universal": "Universal"}
    for first, form, arity, body in product(first_parents, ALIASES, range(3), BODIES):
        name = f"{PREFIX}filtered_{first}_{form}_{arity}_{body}"
        if body == "plain":
            yield name, None, "multiple parents require an anonymous template"
            continue
        definitions = "trait Universal extends Any\n" if first == "universal" else ""
        definitions += "class C[T](val n: Int = 3):\n  def this(a: Int, b: Int) = this(100 * a + b)\n"
        declaration, written = alias(form, "C")
        args = ("", "(7)", "(7, 11)")[arity]
        source = (definitions + declaration + "@main def capacity(): Unit =\n"
                  + f"  val q = new {first_parents[first]} with {written}{args}{BODIES[body]}\n"
                  + f"  assert(q.n == {(3, 7, 711)[arity]})\n  println(q.n)\n")
        yield name, source, None


def cells():
    parents = [*CLASSES, "trait", *("trait_" + k for k in CLASSES)]
    for parent, form, arity, body in product(parents, ALIASES, range(3), BODIES):
        name = f"{PREFIX}{parent}_{form}_{arity}_{body}"
        after = parent.startswith("trait_")
        if after and body == "plain":
            yield name, None, "multiple parents require an anonymous template"
            continue
        kind = parent.removeprefix("trait_")
        cls, definitions, result = ("Parent", "", "q.inherited") if kind == "trait" else CLASSES[kind]
        args = ("()", "(7)", "(7, true)" if kind == "queue" else "(7, 11)")[arity]
        directive = ""
        if kind == "queue":
            directive = "//> using platform jvm\n// std: scala-library\n"
        if after or kind == "trait":
            definitions += TRAIT
        declaration, written = alias(form, "Parent" if after else cls)
        if after:
            written += f" with {cls}[String]"
        source = (directive + definitions + declaration + "@main def capacity(): Unit =\n"
                  + f"  val q = new {written}{args}{BODIES[body]}\n  println({result})\n")
        if kind == "queue" and arity == 2:
            # The serialized lock retains the selected fairness policy.
            source += ('  val bytes = new java.io.ByteArrayOutputStream()\n'
                       '  val stream = new java.io.ObjectOutputStream(bytes)\n'
                       '  stream.writeObject(q)\n  stream.close()\n'
                       '  println(bytes.toString("ISO-8859-1").contains("ReentrantLock$FairSync"))\n')
        yield name, source, None
    yield from filtered_first_cells()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cells", "write", "check"))
    parser.add_argument("directory", nargs="?", type=Path)
    parser.add_argument("--cases", type=Path, default=Path("tests/cases"))
    args = parser.parse_args()
    if args.mode != "check" and args.directory is None:
        parser.error("cells and write require a cells directory")
    programs = {}
    excluded = {}
    for name, source, rule in cells():
        if rule:
            excluded[name] = rule
        else:
            programs[name] = source
    print(f"alias parent: {len(programs)} programs, {len(excluded)} not programs by rule")
    if args.mode == "cells":
        args.directory.mkdir(parents=True, exist_ok=True)
        for name, source in programs.items():
            root = args.directory / name
            (root / "use").mkdir(parents=True, exist_ok=True)
            (root / "main.txt").write_text("capacity\n")
            (root / "use" / f"{name}.scala").write_text(source)
        (args.directory / "cells.txt").write_text("".join(n + "\n" for n in programs))
        (args.directory / "excluded.tsv").write_text("".join(f"{n}\t{r}\n" for n, r in excluded.items()))
        return
    files = {}
    seen = set()
    record = (args.directory / "scalac.tsv" if args.directory else RECORD).read_bytes()
    for row in record.decode().splitlines():
        name, build, leg, verdict = row.split("\t", 3)
        if name in seen or (build, leg) != ("whole", "run"):
            raise SystemExit(f"unexpected oracle row: {row}")
        seen.add(name)
        source = programs[name]
        if args.directory and (args.directory / name / "use" / f"{name}.scala").read_text() != source:
            raise SystemExit(f"oracle source differs: {name}")
        if verdict.startswith("ok:"):
            files[name + ".scala"] = source
            files[name + ".expected"] = verdict[3:].replace("|", "\n") + "\n"
        elif not verdict.startswith(f"err:{name}.scala:"):
            raise SystemExit(f"unlocated oracle failure: {row}")
    if seen != programs.keys():
        raise SystemExit(f"incomplete oracle: {len(seen)} of {len(programs)}")
    if args.mode == "write":
        RECORD.write_bytes(record)
        args.cases.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (args.cases / name).write_text(content)
    if record != RECORD.read_bytes():
        raise SystemExit("alias parent: recorded and live scalac results differ")
    found = {p.name for p in args.cases.glob(PREFIX + "*")}
    differing = found.symmetric_difference(files)
    differing.update(n for n in found.intersection(files) if (args.cases / n).read_bytes() != files[n].encode())
    if differing:
        raise SystemExit("alias parent: differs " + " ".join(sorted(differing)))
    print(f"alias parent: {len(files) // 2} runnable cases match scalac")


if __name__ == "__main__":
    main()
