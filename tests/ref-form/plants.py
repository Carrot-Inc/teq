"""Run the complete comparison again after changing one collected record."""
from contextlib import redirect_stdout
from dataclasses import replace
import io
import re
import sys
import tempfile
import time
from pathlib import Path

from compiler_plants import compiler_plants
from trees import Invalid, Trees


def redirect(dump, *, second):
    tree = Trees(dump, "scalac")
    binds = [a for a, n in tree.nodes.items() if n.tag == "BIND" and n.name == "i"]
    if len(binds) != 2:
        raise Invalid("expected two i binders")
    if second and tree.nodes[binds[0]].owners[:-1] != tree.nodes[binds[1]].owners[:-1]:
        raise Invalid("ordinal plant needs both binders in one owner")
    target = binds[1] if second else next(a for a, n in tree.nodes.items() if n.tag == "INTconst")
    pattern = rf"^( *\d+: *TERMREFdirect ){binds[0]}$"
    planted, count = re.subn(pattern, lambda m: m[1] + str(target), dump, count=1, flags=re.M)
    if count != 1:
        raise Invalid("missing first arm's direct reference")
    return planted


def self_test(records, check, process, teq, library):
    def index(case, side="teq"):
        return next(i for i, r in enumerate(records) if (r.case, r.cell, r.side) == (case, "rhs", side))

    def substitute(i, **changes):
        return [*records[:i], replace(records[i], **changes), *records[i+1:]]

    i = index("module")
    first = records[i]
    wrong = records[index("case-object", "scalac")].dump

    def binder(case, second):
        oracle = records[index(case, "scalac")]
        return substitute(index(case), dump=redirect(oracle.dump, second=second))

    timed_out = process([sys.executable, "-c", "import time; time.sleep(10)"], seconds=1)
    failed = process([sys.executable, "-c", "raise SystemExit(1)"])
    if (timed_out.returncode, failed.returncode) != (124, 1):
        raise Invalid("could not plant the timeout and failed process statuses")
    def owner_renamed(case):
        # This compiler's rendering moved within its listed kind: the selection's owner type renamed.
        rows = records
        for cell in ("arg", "rhs"):
            j = next(k for k, r in enumerate(rows) if (r.case, r.cell, r.side) == (case, cell, "teq"))
            dump, count = re.subn(r"^( *\d+: *TYPEREF \d+ \[)O\$\]$", r"\1Q$]", rows[j].dump, flags=re.M)
            if count < 1:
                raise Invalid("missing owner type to rename")
            rows = [*rows[:j], replace(rows[j], dump=dump), *rows[j+1:]]
        return rows

    def unrelated(case):
        # A listed cell's trees replaced by an unrelated module's: a difference of another kind than its line's.
        rows = records
        for cell in ("arg", "rhs"):
            j = next(k for k, r in enumerate(rows) if (r.case, r.cell, r.side) == (case, cell, "teq"))
            rows = [*rows[:j], replace(rows[j], dump=records[index("module", "scalac")].dump), *rows[j+1:]]
        return rows

    def identifier_renamed(case):
        # An identifier is read with its name: the first wildcard of this compiler's trees renamed.
        j = index(case)
        dump, count = re.subn(r"^( *\d+: *IDENT \d+ \[)_\]$", r"\1x]", records[j].dump, count=1, flags=re.M)
        if count != 1:
            raise Invalid("missing wildcard identifier")
        return substitute(j, dump=dump)

    plants = [
        ("missing", records[:i] + records[i+1:], 2),
        ("malformed", substitute(i, dump=first.dump.replace("VALDEF(", "<bad>(", 1)), 2),
        ("duplicate", [first, *records], 2),
        ("unknown cell", [replace(first, cell="unknown"), *records], 2),
        ("timeout", substitute(i, status=timed_out.returncode), 2),
        ("failed process", substitute(i, status=failed.returncode), 2),
        ("wrong module", substitute(i, dump=wrong), 1),
        ("binder to literal", binder("desugar-case-unapply", False), 2),
        ("binder to second arm", binder("match-binders", True), 1),
        ("listed cell, unrelated difference", unrelated("qualified-this"), 1,
         "('qualified-this', 'arg'): listed as '3 class-qualified this written as THIS', observed '4 structural"),
        ("listed cell, this compiler's rendering moved within its kind", owner_renamed("call-import"), 1,
         "('call-import', 'arg'): this compiler's rendering changed"),
        ("identifier renamed", identifier_renamed("match-binders"), 1, "('match-binders', 'rhs'): unlisted difference"),
    ]
    for name, rows, expected, *reason in plants:
        start = time.monotonic()
        if reason:
            with redirect_stdout(io.StringIO()) as output:
                actual = check(rows, verbose=True)
            if reason[0] not in output.getvalue():
                raise Invalid(f"{name}: missing {reason[0]!r} in\n{output.getvalue()}")
        else:
            actual = check(rows, verbose=False)
        print(f"plant {name}: exit {actual} ({time.monotonic()-start:.3f}s)")
        if actual != expected:
            raise Invalid(f"{name}: expected {expected}, got {actual}")
    with tempfile.TemporaryDirectory(dir="out/ref-form") as tmp:
        compilers_ok = compiler_plants(Path(tmp).resolve(), teq.resolve(), library.resolve())
    print(f"self-test: clean control passed, {len(plants)}/{len(plants)} record plants rejected, "
          f"compiler and recorder plants {'passed' if compilers_ok else 'FAILED'}")
    return int(not compilers_ok)
