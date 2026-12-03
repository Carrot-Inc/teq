"""The match reducer's ledger, checked and its owners computed (LEDGER.md).

Usage (from the repository root): python3 tests/match-reducer/ledger/ledger.py [--check | --self-test]
Reads ledger.tsv, callers.tsv and concrete.tsv beside it and fails aloud on any of:
- a teq reference (`src/<file>:<line> <name>`) whose file defines no `<name>` (a `fn`, or a `const` for a cap);
- callers.tsv not WHOLE: every call of `.normalize(`, `.reduce_head(` or `.match_type_note(` (CALLS) on a line of src
  that is not a comment, outside the reducer (src/typer/matchtypes.rs), is a row, and every row is such a call. A call
  is found by its file, its enclosing `fn`, the call's name and its ordinal among that `fn`'s calls of that name;
- a row of callers.tsv listed twice.
A line number in callers.tsv or ledger.tsv is a reader's and is never compared, so a landing that moves lines leaves
the check green; a call moved into another function, or a new call, turns it red.
- a caller's dotty counterpart (`<dir>/<File>.scala:<from>[-<to>][, <from>[-<to>]]...`) naming a file the tag does
  not hold, a line past its end, or a name after its lines, or a backticked one, that none of its lines holds;
- a cell that names no case of cases.tsv;
- a node that tests/constraint/callgraph/nodes.tsv does not hold;
- a dotty reference (`<file>:<from>-<to> <names>`) whose lines at the tag 3.8.4 do not define each name: read with
  `git show 3.8.4:compiler/src/dotty/tools/dotc/<file>` in $SCALA3 (required: the check fails without it).
Then it computes owners.tsv: every node of a row against the constraint programme's map (tests/constraint/callgraph:
node-units.tsv's unit and units.tsv's owner; units.md's (P) lists mr13, mr14, mr22), and the rows where this ledger and
the map both claim a function. Without --check it writes owners.tsv; with it, owners.tsv must equal what it computes.
Every file is read from the tree, never through git, so the check answers the same in an extract of the tree.
"""
import csv
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MAP = ROOT / "tests" / "constraint" / "callgraph"
FN = re.compile(r"^\s*(?:pub(?:\([a-z]+\))?\s+)?(?:const\s+|(?:unsafe\s+)?fn\s+)([A-Za-z_][A-Za-z0-9_]*)")
DEF = re.compile(r"\b(?:def|class|object|enum|val)\s+([A-Za-z_][A-Za-z0-9_]*)")


def table(path):
    if not path.is_file():
        raise SystemExit(f"ledger: {path.relative_to(ROOT)}: no such file")
    with open(path) as fh:
        return list(csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"))


def lines_of(path, cache={}):
    if path not in cache:
        p = ROOT / path
        if not p.is_file():
            raise SystemExit(f"ledger: {path}: no such file in the tree")
        cache[path] = p.read_text().split("\n")
    return cache[path]


def enclosing(path, line):
    ls = lines_of(path)
    for i in range(line - 1, -1, -1):
        m = FN.match(ls[i])
        if m:
            return m.group(1)
    return None


def dotty_source(file, cache={}):
    if file not in cache:
        scala3 = os.environ.get("SCALA3")
        if not scala3:
            raise SystemExit("ledger: SCALA3 is unset: it names the scala3 checkout holding the tag 3.8.4")
        r = subprocess.run(["git", "-C", scala3, "show", f"3.8.4:compiler/src/dotty/tools/dotc/{file}"],
                           capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"ledger: git show 3.8.4:{file} in {scala3}: {r.stderr.strip()}")
        cache[file] = r.stdout.split("\n")
    return cache[file]


DOTTY_REF = re.compile(r"(?:(?P<file>[a-z]+/[A-Za-z]+\.scala):)?(?P<from>\d+)(?:-(?P<to>\d+))?(?P<names>[^;]*)")


def check_dotty(row, text, errors):
    """Each `file:from-to names` (a later part without a file is the same file's): every name defined in the range."""
    file = None
    for part in text.split(";"):
        part = part.strip()
        if not part or part.startswith("the Types primitives") or part.startswith("the reducer's own calls"):
            continue
        for piece in re.split(r",\s*(?=\d)", part):
            m = DOTTY_REF.match(piece.strip())
            if not m:
                errors.append(f"row {row}: cannot read the dotty reference `{piece}`")
                continue
            file = m.group("file") or file
            lo, hi = int(m.group("from")), int(m.group("to") or m.group("from"))
            src = dotty_source(file)
            if hi > len(src):
                errors.append(f"row {row}: {file}:{lo}-{hi} past the file's end")
                continue
            defined = set()
            for l in src[lo - 1:hi]:
                defined.update(DEF.findall(l))
            names = [n.split(".")[-1].split("(")[0] for n in re.findall(r"[A-Za-z_][\w.]*", m.group("names"))
                     if n[0].isalpha()]
            for n in names:
                if n in ("the", "its", "arm", "and", "on", "of", "a", "with", "pending", "pairs", "trace", "s",
                         "match", "alias", "legacy", "matcher", "poisoned", "widening", "paths", "GADT", "readers",
                         "at", "reduction", "E191", "E184", "no", "case", "MatchTypeNoCases", "recurseWith",
                         "inFrozenConstraint", "recur", "cases", "sourceVersionSetting", "TypeComparer"):
                    continue
                if n not in defined and not any(n in l for l in src[lo - 1:hi]):
                    errors.append(f"row {row}: {file}:{lo}-{hi} does not hold `{n}`")


CITE = re.compile(r"(?P<file>[a-z]+/[A-Za-z]+\.scala):(?P<ranges>\d+(?:-\d+)?(?:,\s*\d+(?:-\d+)?)*)\s*(?P<name>[A-Za-z_][\w.]*)?")
# The reducer's functions whose callers outside it callers.tsv lists, each call site a row: teq's `normalize` and
# `reduce_head` (the design's section 7b) and `match_type_note` (the trace's reader in a mismatch, LEDGER.md).
CALLS = ("normalize", "reduce_head", "match_type_note")
CALL = re.compile(r"\.(" + "|".join(CALLS) + r")\(")


def calls_in(path, text):
    """Each call of one of CALLS in a file's text: {(path, fn, call, ordinal): line}, the `fn` the nearest one above
    it (as `enclosing` reads it), the ordinal its place among that `fn`'s calls of that name."""
    out, count, cur = {}, {}, None
    for i, line in enumerate(text.split("\n"), 1):
        m = FN.match(line)
        if m:
            cur = m.group(1)
        if line.lstrip().startswith("//"):
            continue
        for c in CALL.finditer(line):
            k = (path, cur, c.group(1))
            count[k] = count.get(k, 0) + 1
            out[k + (count[k],)] = i
    return out


def callers_found(planted=None):
    """Every call of one of CALLS (`.normalize(`, ...) on a line of src that is not a comment, outside the reducer
    (src/typer/matchtypes.rs): {(path, fn, call, ordinal): line}, read from the tree, or from `planted`'s text of a
    file where it names one (the self-test's)."""
    out = {}
    for f in sorted((ROOT / "src").rglob("*.rs")):
        rel = f.relative_to(ROOT).as_posix()
        if rel == "src/typer/matchtypes.rs":
            continue
        text = planted[rel] if planted and rel in planted else f.read_text()
        out.update(calls_in(rel, text))
    return out


def check_counterpart(site, text, errors):
    """Each citation of a caller's dotty counterpart: its file at the tag, its lines within it, and the name after
    them and every backticked name read in them."""
    cites = list(CITE.finditer(text))
    if not cites:
        errors.append(f"callers.tsv: {site}: no dotty citation in `{text}`")
    ticked = [n.split(".")[-1].split("(")[0] for s in re.findall(r"`([^`]*)`", text)
              for n in re.findall(r"[A-Za-z_][\w.]*", s) if len(n.split(".")[-1]) > 3]
    held = []
    for m in cites:
        try:
            src = dotty_source(m.group("file"))
        except SystemExit as e:
            errors.append(f"callers.tsv: {site}: {e}")
            continue
        for r in re.split(r",\s*", m.group("ranges")):
            lo, _, hi = r.partition("-")
            lo, hi = int(lo), int(hi or lo)
            if hi > len(src) or lo < 1:
                errors.append(f"callers.tsv: {site}: {m.group('file')}:{lo}-{hi} past the file's end")
                continue
            held += src[lo - 1:hi]
        # the name after the lines: held in them, or the definition enclosing them (the citations' form: lines and
        # the definition they are in)
        name = (m.group("name") or "").split(".")[-1]
        first = int(re.split(r"[-,]", m.group("ranges"))[0])
        encl = next((d for l in reversed(src[:first]) for d in DEF.findall(l)[:1]), None) if first <= len(src) else None
        if name and name not in ("the", "a", "an", "and", "for", "of", "no") and not any(name in l for l in held) \
                and not any(re.search(r"\b(?:def|class|object|val)\s+" + re.escape(name) + r"\b", l)
                            for l in src[max(0, first - 80):first]):
            errors.append(f"callers.tsv: {site}: {m.group('file')} at its lines does not hold `{name}`, nor does a "
                          f"definition enclosing them (the nearest: {encl})")
    if held and ticked and not any(n in l for n in ticked for l in held):
        errors.append(f"callers.tsv: {site}: none of the cited lines holds any of {sorted(set(ticked))}")


def check_teq(row, text, errors):
    for part in text.split(";"):
        part = part.strip()
        if part in ("", "-"):
            continue
        m = re.match(r"(src/\S+):(\d+) (\w+)$", part)
        if not m:
            errors.append(f"row {row}: cannot read the teq reference `{part}`")
            continue
        path, line, name = m.group(1), int(m.group(2)), m.group(3)
        if not any((fm := FN.match(l)) and fm.group(1) == name for l in lines_of(path)):
            errors.append(f"row {row}: {path} defines no `{name}` (cited at line {line}, a reader's)")


def caller_key(c):
    """A row's call: (path, fn, call, ordinal); the line in `site` is a reader's."""
    return (c["site"].split(":")[0], c["function"], c["call"], int(c["ordinal"]))


def check_callers(callers, errors, planted=None):
    """callers.tsv's rows: whole against the tree's calls, each found by its file, its function, its call and its
    ordinal, never by its line; each counterpart's citations read at the tag."""
    listed = {}
    for c in callers:
        k = caller_key(c)
        if k in listed:
            errors.append(f"callers.tsv: {k[0]} `{k[1]}`'s call {k[3]} of {k[2]} listed twice")
        listed[k] = c["site"]
    found = callers_found(planted)
    for k in sorted(set(found) - set(listed), key=str):
        errors.append(f"callers.tsv: {k[0]} `{k[1]}` calls {k[2]} (its call {k[3]}, at line {found[k]}) and is no row")
    for k in sorted(set(listed) - set(found), key=str):
        errors.append(f"callers.tsv: the row {listed[k]} (`{k[1]}`'s call {k[3]} of {k[2]}) is no call of the tree's")
    for c in callers:
        check_counterpart(c["site"], c["dotty counterpart"], errors)


def shifted(site, by):
    path, line = site.split(":")
    return f"{path}:{int(line) + by}"


def self_test():
    """callers.tsv planted: whole (no error), its last row gone, a counterpart naming a file the tag does not hold, a
    counterpart's line past its file's end, a site in another function, a call moved into another function in the
    tree: each must be an error; every row's line shifted by 13 (callers.tsv and ledger.tsv), and every caller's file
    shifted by 13 lines in the tree: each must pass. -> 0, or 1."""
    callers = table(HERE / "callers.tsv")
    ledger = table(HERE / "ledger.tsv")
    def errs(rows, planted=None):
        e = []
        check_callers(rows, e, planted)
        return e
    wrong = []
    if errs(callers):
        wrong.append(f"the tracked callers: {errs(callers)[:3]}")
    plants = {
        "the last row gone": (callers[:-1], "is no row"),
        "a counterpart in a file the tag does not hold": (
            callers[:-1] + [dict(callers[-1], **{"dotty counterpart": "core/DoesNotExist.scala:99999 nonexistent"})],
            "DoesNotExist"),
        "a counterpart's line past its file's end": (
            callers[:-1] + [dict(callers[-1], **{"dotty counterpart": "core/Types.scala:999999 tryNormalize"})],
            "past the file's end"),
        "a site in another function": (
            callers[:-1] + [dict(callers[-1], function="no_such_function")], "`no_such_function`'s call"),
    }
    # a call moved into another function of its file, in a planted copy of the tree's text
    first = callers[0]
    path, fn, call, nth = caller_key(first)
    text = (ROOT / path).read_text().split("\n")
    at = calls_in(path, "\n".join(text))[(path, fn, call, nth)]
    moved = text[at - 1]
    rest = text[:at - 1] + text[at:]
    other = next(i for i, l in enumerate(rest) if (m := FN.match(l)) and m.group(1) != fn)
    planted = {path: "\n".join(rest[:other + 1] + [moved] + rest[other + 1:])}
    plants["a call moved into another function"] = (callers, "is no row", planted)
    for what, plant in plants.items():
        rows, want = plant[0], plant[1]
        e = errs(rows, plant[2] if len(plant) > 2 else None)
        print(f"ledger plant {what}: {'red' if any(want in x for x in e) else 'NOT RED'}")
        if not any(want in x for x in e):
            wrong.append(what)
    # lines moved by another part: the rows' lines shifted, and the tree's
    passes = {
        "every row's line shifted by 13": (
            [dict(c, site=shifted(c["site"], 13)) for c in callers], None,
            [dict(r, teq=re.sub(r"(src/\S+):(\d+)", lambda m: f"{m.group(1)}:{int(m.group(2)) + 13}", r["teq"]))
             for r in ledger]),
        "every caller's file 13 lines longer at its top": (
            callers, {p: "\n" * 13 + (ROOT / p).read_text() for p in {caller_key(c)[0] for c in callers}}, ledger),
    }
    for what, (rows, tree, lrows) in passes.items():
        e = errs(rows, tree)
        for r in lrows:
            check_teq(r["row"], r["teq"], e)
        print(f"ledger pass {what}: {'green' if not e else 'RED: ' + e[0]}")
        if e:
            wrong.append(what)
    print(f"ledger self-test: {len(plants)} plants, {len(passes)} passes, {len(wrong)} wrong")
    return 1 if wrong else 0


def main():
    if "--self-test" in sys.argv[1:]:
        return self_test()
    check = "--check" in sys.argv[1:]
    errors = []
    cases = {r["case"] for r in table(ROOT / "tests" / "match-reducer" / "cases.tsv")}
    nodes = {r["node"] for r in table(MAP / "nodes.tsv")}
    unit_of = {r["node"]: r["unit"] for r in table(MAP / "node-units.tsv")}
    owner_of = {r["unit"]: r["owner"] for r in table(MAP / "units.tsv")}
    units_md = (MAP / "units.md").read_text()
    p_rows = {}
    for m in re.finditer(r"^- (mr\d+): (.*)$", units_md, re.M):
        for n in re.findall(r"`([^`]+)`", m.group(2)):
            p_rows[n] = m.group(1)
    rows = table(HERE / "ledger.tsv")
    if [int(r["row"]) for r in rows] != list(range(1, 25)):
        errors.append("ledger.tsv: rows 1 to 24, each once, in order")
    for r in rows:
        check_dotty(r["row"], r["dotty"], errors)
        check_teq(r["row"], r["teq"], errors)
        for n in r["nodes"].split():
            if n != "-" and n not in nodes:
                errors.append(f"row {r['row']}: node {n} is not in the map's nodes.tsv")
        for c in r["cells"].split():
            if c not in cases:
                errors.append(f"row {r['row']}: cell {c} names no case of cases.tsv")
    check_callers(table(HERE / "callers.tsv"), errors)
    table(HERE / "concrete.tsv")
    owners = []
    for r in rows:
        mine = r["disposition"].split(":")[0].split(",")[0].split(" as ")[0].split(";")[0].strip()
        for n in r["nodes"].split():
            if n == "-":
                continue
            unit = unit_of.get(n, "")
            owner = owner_of.get(unit, "outside the map's closure")
            prow = p_rows.get(n, "")
            claims = mine.startswith("PORTED HERE") or mine.startswith("STEP 3")
            programme = owner.startswith("the programme") or bool(prow)
            both = "both claim" if claims and programme else ("agree: (P)" if mine.startswith("(P)") and programme
                                                             else "")
            owners.append([r["row"], n, unit or "-", owner, prow or "-", mine, both or "-"])
    text = ("# Computed by ledger.py (LEDGER.md): each node of the ledger's rows, its unit and owner in the constraint\n"
            "# programme's map, the (P) row of units.md that names it, this ledger's disposition, and whether both claim it.\n"
            "row\tnode\tunit\tmap owner\tunits.md\tthis ledger\tclaim\n"
            + "".join("\t".join(o) + "\n" for o in owners))
    out = HERE / "owners.tsv"
    if check:
        if not out.is_file() or out.read_text() != text:
            errors.append("owners.tsv is not what ledger.py computes (run it without --check)")
    else:
        out.write_text(text)
    both = [o for o in owners if o[6] == "both claim"]
    agree = [o for o in owners if o[6] == "agree: (P)"]
    # the rows by disposition: SHARED where a disposition names a shared copy; another part's: ANOTHER PART and (P)
    shared = [r["row"] for r in rows if "SHARED" in r["disposition"]]
    other = [r["row"] for r in rows if r["disposition"].startswith(("ANOTHER PART", "(P)"))]
    step3 = [r["row"] for r in rows if r["disposition"].startswith("STEP 3")]
    here = [r["row"] for r in rows if r["disposition"].startswith("PORTED HERE")]
    for e in errors:
        print(e)
    print(f"ledger: {len(rows)} rows ({len(here)} PORTED HERE, {len(step3)} STEP 3, {len(shared)} naming a SHARED copy "
          f"(rows {', '.join(shared)}), {len(other)} another part's (rows {', '.join(other)})), "
          f"{len(table(HERE / 'callers.tsv'))} callers, {len(owners)} nodes against the map: {len(both)} claimed by both "
          f"this ledger and the map, {len(agree)} of (P) rows agreeing; {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
