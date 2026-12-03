#!/usr/bin/env python3
"""tests/typed-tree/roots.py: the typed program's ROOTS against the dump's, generated from the source.

Every field of a struct of src/tir.rs, src/tir/*.rs and src/typer/*.rs whose type holds a typed expression (a
`TExprId`, directly or in a container; an arena of functions, classes, quotes or quote patterns; an inline definition
or an expansion; and in src/tir* a list of expressions or statements, `ListRef`, and a class's initialisers, `TInit`),
with how many times each CONSUMER reads a field of its name (a `.field` access in the consumer's files):
  pickle   src/tasty/write/**         the pickle writer
  js       src/emit/**                the JavaScript emitter
  jvm      src/jvm/**                 the JVM back end
  interp   src/interp/**              the interpreter
  inliner  src/typer/inline*.rs, src/typer/loader/bodies.rs   a module's inliner, of its own and of loaded bodies
A count is of the NAME: a field of another struct of that name counts too, so the counts are an upper bound.

Beside each, where the dump prints it, as roots.tsv says (a line a field, `Struct::field` or `Struct::*`, a tab, the
verdict, a tab, what): `root` (a root of the dump's root list, `Worker::dump_roots`, its labels in backquotes before
the first `;`), `part` (printed as a part of a node or a root named), `unreached` (expressions the program holds and a
consumer writes that no root reaches: the dump prints less than the program holds), `record` (a record on nodes the
dump prints, not printed) or `not held` (no record of the program when the dump runs). A field a consumer reads with no
verdict fails; so does a verdict that names no field of the scan, a `root` whose field the root list does not read
(no `.field` in `dump_roots` or `dump_class_roots`), and a `part` whose field the dump does not read at all, nor
the reader its line names in backquotes (`expr_list`, a method of the program that reads the field).

No argument: the table, then its count line; exit 1 on a failure. `table()` gives both to the suite (run.py)."""
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERDICTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roots.tsv")
DUMP = "src/typer/dump.rs"
# The functions of dump.rs that make its root list: a `root` verdict's field is read in one of them.
ROOT_FUNCTIONS = ("dump_roots", "dump_class_roots")
FIELD = re.compile(r'^\s*pub(?:\([a-z]+\))?\s+([a-z_][a-z0-9_]*)\s*:\s*(.+?),?\s*$')
STRUCT = re.compile(r'^\s*pub(?:\([a-z]+\))?\s+struct\s+([A-Z][A-Za-z0-9_]*)')
HOLDS = re.compile(r'\bTExprId\b|\bArena<TFun>|\bArena<TClass>|\bVec<TClass>|\bArena<TQuote>|\bArena<TQuotePat>'
                   r'|\bInlineDefinition\b|\bExpansion\b')
# In the typed program's own files, the lists of expressions and statements and the initialisers hold them too.
HOLDS_TIR = re.compile(r'\bListRef\b|\bTInit\b')
CONSUMERS = [
    ("pickle", lambda p: p.startswith("src/tasty/write/")),
    ("js", lambda p: p.startswith("src/emit/")),
    ("jvm", lambda p: p.startswith("src/jvm/")),
    ("interp", lambda p: p.startswith("src/interp/")),
    ("inliner", lambda p: re.match(r"src/typer/inline[a-z_]*\.rs$", p) is not None or p == "src/typer/loader/bodies.rs"),
]
VERDICT_KINDS = ("root", "part", "unreached", "record", "not held")


def sources(root):
    """The .rs files under src/, by their path from the tree's top."""
    out = {}
    for d, _, names in os.walk(os.path.join(root, "src")):
        for n in names:
            if n.endswith(".rs"):
                p = os.path.join(d, n)
                with open(p, encoding="utf-8") as fh:
                    out[os.path.relpath(p, root).replace(os.sep, "/")] = fh.read()
    return out


def scan(texts):
    """(struct, field, type, file) of every field that holds a typed expression."""
    fields = []
    for f in sorted(texts):
        tir = f == "src/tir.rs" or f.startswith("src/tir/")
        if not (tir or (f.startswith("src/typer/") and f.count("/") == 2)):
            continue
        cur = None
        for line in texts[f].split("\n"):
            sm = STRUCT.match(line)
            if sm:
                cur = sm.group(1)
                continue
            if cur and line.startswith("}"):
                cur = None
                continue
            fm = FIELD.match(line)
            if cur and fm and (HOLDS.search(fm.group(2)) or (tir and HOLDS_TIR.search(fm.group(2)))):
                fields.append((cur, fm.group(1), fm.group(2).strip(), f))
    return fields


def function_text(text, name):
    """The text of `fn name` in `text`: from its line to the next line that closes at its own indentation."""
    m = re.search(r"^( *)(?:pub(?:\([a-z]+\))? )?fn " + re.escape(name) + r"\b.*$", text, re.M)
    if not m:
        return ""
    end = re.compile(r"^" + m.group(1) + r"\}\s*$", re.M).search(text, m.end())
    return text[m.start():end.end() if end else len(text)]


def labels(verdicts):
    """The labels of the `root` verdicts, each a pattern of the start of a line of a record: the backquoted words
    before the first `;` of its line, `<...>` standing for any text."""
    out = {}
    for key, (kind, what) in verdicts.items():
        if kind == "root":
            for label in re.findall(r"`([^`]+)`", what.split(";", 1)[0]):
                out[label] = re.compile(re.sub(r"<[^>]*>", lambda _: ".+?", re.escape(label).replace(r"\<", "<").replace(r"\>", ">")))
    return out


def read_verdicts(path):
    """roots.tsv's verdicts by key, and its malformed or repeated lines."""
    verdicts, problems = {}, []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 3 or parts[1] not in VERDICT_KINDS or not parts[2] or "::" not in parts[0]:
                problems.append(f"roots.tsv line {n}: malformed: {line[:100]!r}")
            elif parts[0] in verdicts:
                problems.append(f"roots.tsv: {parts[0]} given twice")
            else:
                verdicts[parts[0]] = (parts[1], parts[2])
    return verdicts, problems


def table(root=ROOT, verdicts_path=VERDICTS):
    """(the table's rows, its count line, its failures), of the tree at `root` against the verdicts at `verdicts_path`."""
    texts = sources(root)
    fields = scan(texts)
    names = sorted({f[1] for f in fields})
    counts = defaultdict(lambda: defaultdict(int))
    for p, t in texts.items():
        for c, pred in CONSUMERS:
            if pred(p):
                for name in names:
                    n = len(re.findall(r"\." + re.escape(name) + r"\b(?!\s*\()", t))
                    counts[name][c] += n
    verdicts, failures = read_verdicts(verdicts_path)
    dump = texts.get(DUMP, "")
    roots_text = "".join(function_text(dump, f) for f in ROOT_FUNCTIONS)
    for f in ROOT_FUNCTIONS:
        if not function_text(dump, f):
            failures.append(f"{DUMP}: no fn {f}")
    keys = {f"{s}::{n}" for s, n, _, _ in fields}
    structs = {s for s, _, _, _ in fields}
    for key in sorted(verdicts):
        struct, field = key.split("::", 1)
        if (field == "*" and struct not in structs) or (field != "*" and key not in keys):
            failures.append(f"roots.tsv: {key} names no field the scan finds")
    rows, tally = [], defaultdict(int)
    for s, n, ty, f in fields:
        reads = [counts[n][c] for c, _ in CONSUMERS]
        verdict = verdicts.get(f"{s}::{n}") or verdicts.get(f"{s}::*")
        if verdict is None:
            if any(reads):
                failures.append(f"{s}::{n} ({f}): read by a consumer, no verdict in roots.tsv")
                verdict = ("UNACCOUNTED", "-")
            else:
                verdict = ("no consumer", "-")
        elif verdict[0] == "root" and not re.search(r"\." + re.escape(n) + r"\b", roots_text):
            failures.append(f"{s}::{n}: a root by roots.tsv, which the root list ({', '.join(ROOT_FUNCTIONS)}) does not read")
        elif verdict[0] == "part" and not re.search(r"\." + re.escape(n) + r"\b", dump) \
                and not any(re.search(r"(?:\.|fn )" + re.escape(r) + r"\(", dump) for r in re.findall(r"`([a-z_]+)`", verdict[1])):
            failures.append(f"{s}::{n}: printed as a part by roots.tsv, which {DUMP} does not read (nor the reader it names)")
        tally[verdict[0]] += 1
        rows.append([s, n, ty[:60], f] + [str(r) for r in reads] + list(verdict))
    line = (f"typed-tree roots: {len(fields)} fields hold a typed expression, {len(fields) - tally['no consumer']} read "
            f"by a consumer: {tally['root']} printed as roots, {tally['part']} printed as parts; {tally['unreached']} held "
            f"that no root reaches (the dump prints less than the program holds), {tally['record']} records on printed "
            f"nodes not printed, {tally['not held']} not the program's when the dump runs; {tally['UNACCOUNTED']} without "
            f"a verdict; {len(failures)} failed")
    return rows, line, failures


def main():
    rows, line, failures = table()
    print("struct\tfield\ttype\tdeclared in\t" + "\t".join(c for c, _ in CONSUMERS) + "\tdump\twhat")
    for r in rows:
        print("\t".join(r))
    for f in failures:
        print(f"FAIL {f}")
    print(line)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
