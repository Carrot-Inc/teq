#!/usr/bin/env python3
"""tests/support/dirs_read.py [--update | --self-test]: every directory of tests/ that holds programs or expectations
directly (a .scala, .sc, .java, .expected or .check file of the tree; a nested directory on its own) is proved run by a
run record, or counted on tests/support/dirs-unproven.txt.

The tree's files are listed by tests/support/tree_files.py: in a repository, its tracked files, and in a tree shipped
without one (a gate machine's), a walk of it; the two must agree in a repository, both ways: a tracked program the walk
would not list, and a program file the repository does not track (which a machine's tree holds, its sync shipping a
worktree's untracked files, and counts), each fail by name.

PROVED: a board row of the directory's own suite names it. Its suite: tests/<top> is the suite <top>, and those whose
board list is named `<top>-<more>` (tests/board/suites/<suite>.tsv, the list tests/support/pending.py holds to every
run of the suite: a row for each test the run judged, none for a test it did not). The row names one of the
directory's programs (its file name without the extension), the directory itself, or a directory above it under
tests/<top>, by its name or by its path from the top (`p/q`). A row that names one of these WHOLE is that name, an `@`
in it or not (`hello@world` names the program hello@world.scala). A row that names none whole and holds an `@`
(`<test>@<count>`, `<test>@<count>/<leg>`, `<test>@<leg>`: a test run at a worker count, on a leg) says the test
`<test>` ran, the part before its last `@`, a path for a test below the top (`p/q@1/js`), and proves what a row
`<test>` proves; what follows its `@` names nothing. One function (`row_reading`) decides a row, for proof and refusal
alike. A row of another suite proves nothing, and neither does a mention of the directory in a script or a
declaration: what a run did is what its record says.

KNOWN WRONG PROOF, kept as the check stood: a row with no `@` is also read by its last path component, so `x/js`
proves any directory of the suite named `js`, run or not. A row read as `<test>@...` takes that component from its
test alone.

REFUSED: a row that names nothing whole, holds an `@`, and whose `<test>` names no directory of its suite (no
program, no directory under its tests/<top>) fails by name: a test so named proves nothing, and is not left to
unprove silently; --update does not take it away.

EXCEPTED: a program tests/support/not-runnable.txt records as not runnable (`<top>/<program>`): its directory and the
directories under it.

UNPROVED: the rest, counted by suite on tests/support/dirs-unproven.txt, one line a suite, written by --update:
`<top><TAB><count><TAB><kind><TAB><the part that ends it>`. Its kind: `rows`, a suite that keeps board rows whose
names do not follow its directories (a rule from a row's name to its directory is to come); `no record`, a suite that
keeps none (a record of the names it ran is to come). The list only shrinks: a suite with more unproved directories
than its count fails by name, each named; one with fewer fails until the commit that proved them writes the list
again (--update); a suite with unproved directories and no line fails. Exit 1 on a failure.

DECLARED BY HAND: a suite's kind and part written by a part, not computed, stand on a comment line directly above its
line, `# by hand: <suite><TAB><kind><TAB><part><TAB><why>` (the kind this check would compute is not the suite's, its
why said). The check fails by name where the line below it is another suite's or none, or its kind or part differs
from the declaration, where a `# by hand:` line is not of that form (refused by --update too, before the list is
written, its bytes kept), and where the check now computes the declared kind and part itself (the declaration says
nothing the check does not: it is taken out by hand, so none outlives its why). --update keeps a declared suite's
declaration, kind and part, and writes its count alone; it drops the declaration with the line when the suite has no
unproved directory left.

--self-test plants each way of being proved and of not being, on planted trees, and counts them."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tree_files  # noqa: E402

EXT = (".scala", ".sc", ".java", ".expected", ".check")
LIST = "tests/support/dirs-unproven.txt"
NOT_RUNNABLE = "tests/support/not-runnable.txt"
BOARD = "tests/board/suites"
PART = "every program directory proved by a run record"
HEADER = """# The directories of tests/ holding programs or expectations that no run record proves run yet, counted by suite
# (tests/support/dirs_read.py, which writes this list with --update and holds the tree to it): <suite>, a tab, its
# count, a tab, its kind (rows: its board rows' names do not follow its directories; no record: it keeps none), a
# tab, the part that ends it. The list only shrinks.
"""


def program_dirs():
    """(how the tree was listed, {directory: [its program and expectation files' names]}), for the directories of
    tests/ holding one directly."""
    how, files = tree_files.listing(".", lambda f: f.startswith("tests/") and f.endswith(EXT), untracked_too=True)
    dirs = {}
    for f in files:
        dirs.setdefault(os.path.dirname(f), []).append(os.path.basename(f))
    return how, dirs


def board_rows():
    """{suite: the names of its board rows}."""
    rows = {}
    if os.path.isdir(BOARD):
        for t in sorted(os.listdir(BOARD)):
            if t.endswith(".tsv"):
                with open(os.path.join(BOARD, t), encoding="utf-8", errors="replace") as fh:
                    rows[t[:-4]] = {l.split("\t")[0] for l in fh if l.strip() and not l.startswith("#")}
    return rows


def top_of(d):
    parts = d.split("/")
    return parts[1] if len(parts) > 1 else "tests"


def suites_of(top, rows):
    return sorted(s for s in rows if s == top or s.startswith(top + "-"))


def dir_names(d, files):
    """What a row may name of the directory `d` holding `files`: its programs, itself and the directories above it
    under its tests/<top>, each by its name and by its path from the top (`p`, `q`, `p/q` for tests/<top>/p/q)."""
    below = d.split("/")[2:]
    return {os.path.splitext(f)[0] for f in files} | set(below) | {"/".join(below[:i]) for i in range(1, len(below) + 1)}


def names_by_top(dirs):
    """{top: every name a row may give a directory of tests/<top>}."""
    names = {}
    for d, files in dirs.items():
        names.setdefault(top_of(d), set()).update(dir_names(d, files))
    return names


def row_reading(row, known):
    """What a board row proves, and the test it is refused for: (names, None) or (empty, test). `known` is every name of
    its suite's directories. A row that names one of them whole is that name, `@` or not; a row with no `@` is read as
    it stands (its last path component too: the known wrong proof the module's docstring names); a row that names
    nothing whole and holds an `@` says its test ran, the part before its last `@`, which proves by its own name and
    its own last component, never by the leg after the `@`, and is refused where it names nothing."""
    if row in known or "@" not in row:
        return {row, row.split("/")[-1]}, None
    test = row.rsplit("@", 1)[0]
    if test in known:
        return {test, test.split("/")[-1]}, None
    return set(), test


def read_rows(s, rows, names):
    """A suite's board rows read: (the names they prove, the refused rows' failures)."""
    tops = sorted(t for t in names if s == t or s.startswith(t + "-"))
    known = set().union(*(names[t] for t in tops)) if tops else set()
    proves, fails = set(), []
    for row in sorted(rows):
        got, test = row_reading(row, known)
        proves |= got
        if test is not None:
            where = " ".join(f"tests/{p}" for p in tops) if tops else f"tests/{s}, which holds no program"
            fails.append(f"{BOARD}/{s}.tsv: the row `{row}` names the test `{test}`, which names no directory of {where}")
    return proves, fails


def proved(d, files, rows, readings):
    """The suite whose row proves the directory, or None."""
    names = dir_names(d, files)
    for s in suites_of(top_of(d), rows):
        if names & readings[s][0]:
            return s
    return None


def excepted():
    """The directories tests/support/not-runnable.txt records as not runnable."""
    out = set()
    if os.path.exists(NOT_RUNNABLE):
        with open(NOT_RUNNABLE, encoding="utf-8") as fh:
            for line in fh:
                if line.strip() and not line.startswith("#"):
                    out.add("tests/" + line.split("\t")[0].strip())
    return out


def census():
    """{suite: [its unproved directories]}, {suite: its kind}, how many proved, how many excepted, how listed, and the
    refused rows' failures."""
    rows, exc = board_rows(), excepted()
    unproved, n_proved, n_excepted = {}, 0, 0
    how, dirs = program_dirs()
    names = names_by_top(dirs)
    readings = {s: read_rows(s, rows[s], names) for s in rows}
    for d, files in sorted(dirs.items()):
        if any(d == e or d.startswith(e + "/") for e in exc):
            n_excepted += 1
        elif proved(d, files, rows, readings):
            n_proved += 1
        else:
            unproved.setdefault(top_of(d), []).append(d)
    kinds = {t: ("rows" if suites_of(t, rows) else "no record") for t in unproved}
    return unproved, kinds, n_proved, n_excepted, how, [f for s in sorted(readings) for f in readings[s][1]]


def read_list():
    counts, fails = {}, []
    if os.path.exists(LIST):
        with open(LIST, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if not line.strip() or line.startswith("#"):
                    continue
                f = line.rstrip("\n").split("\t")
                if len(f) != 4 or not re.fullmatch(r"[0-9]+", f[1]) or f[0] in counts:
                    fails.append(f"{LIST}:{n}: not `<suite>\\t<count>\\t<kind>\\t<part>` once a suite: {line.rstrip()}")
                    continue
                counts[f[0]] = int(f[1])
    return counts, fails


DECLARED = re.compile(r"# by hand: ([^\t]+)\t(rows|no record)\t([^\t]+)\t(.+)")


def read_declarations():
    """The list's declarations by hand -> ({suite: (kind, part, why)}, the failures: a declaration not directly above
    its suite's line, or above a line of another kind or part; the malformed declarations' failures)."""
    decls, fails, malformed = {}, [], []
    if not os.path.exists(LIST):
        return decls, fails, malformed
    with open(LIST, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for n, line in enumerate(lines, 1):
        m = DECLARED.fullmatch(line)
        if not m:
            if line.startswith("# by hand:"):
                malformed.append(f"{LIST}:{n}: not `# by hand: <suite>\\t<kind>\\t<part>\\t<why>`: {line}")
            continue
        suite, kind, part, why = m.groups()
        decls[suite] = (kind, part, why)
        below = lines[n].split("\t") if n < len(lines) else []
        if len(below) != 4 or below[0] != suite:
            fails.append(f"{LIST}:{n}: the declaration by hand of {suite} stands above no line of {suite}")
        elif (below[2], below[3]) != (kind, part):
            fails.append(f"{LIST}:{n + 1}: {suite}'s line is of the kind `{below[2]}` and the part `{below[3]}`, where its "
                         f"declaration by hand says `{kind}` and `{part}` ({why})")
    return decls, fails, malformed


def computed_part(kind):
    """The part --update writes for a suite of the kind it computes."""
    what = "the rule from its rows' names to its directories" if kind == "rows" else "a record of the names it runs"
    return f"{PART}: {what}"


def write_list(unproved, kinds, decls):
    with open(LIST, "w", encoding="utf-8") as fh:
        fh.write(HEADER)
        for t in sorted(unproved):
            if t in decls:
                kind, part, why = decls[t]
                fh.write(f"# by hand: {t}\t{kind}\t{part}\t{why}\n{t}\t{len(unproved[t])}\t{kind}\t{part}\n")
                continue
            fh.write(f"{t}\t{len(unproved[t])}\t{kinds[t]}\t{computed_part(kinds[t])}\n")


def check(update=False):
    try:
        unproved, kinds, n_proved, n_excepted, how, refused = census()
    except tree_files.ListingError as e:
        print("FAIL dirs-read: " + str(e))
        print("dirs-read: the tree could not be listed; 1 failed")
        return 1
    if update:
        decls, _fails, malformed = read_declarations()
        if malformed:   # a declaration --update cannot read is refused before the list is written: its bytes stay
            for f in malformed:
                print("FAIL dirs-read: " + f)
            print(f"dirs-read: --update refused: {LIST} holds a declaration by hand it cannot read; the list is left as it is")
            return 1
        write_list(unproved, kinds, decls)
    counts, fails = read_list()
    decls, decl_fails, malformed = read_declarations()
    fails += malformed + decl_fails + refused
    for t, (kind, part, _why) in sorted(decls.items()):
        if t in kinds and (kinds[t], computed_part(kinds[t])) == (kind, part):
            fails.append(f"{t}'s declaration by hand is what the check computes now ({kind}, {part}): take it out")
    for t in sorted(set(unproved) | set(counts)):
        have, listed = len(unproved.get(t, [])), counts.get(t)
        if listed is None:
            fails.append(f"tests/{t}: {have} directories of programs no run record proves, and {LIST} has no line for it: "
                         + " ".join(unproved[t][:20]) + (" ..." if have > 20 else ""))
        elif have > listed:
            fails.append(f"tests/{t}: {have} directories no run record proves, {LIST} counts {listed}: "
                         + " ".join(unproved[t][:20]) + (" ..." if have > 20 else ""))
        elif have < listed:
            fails.append(f"tests/{t}: {have} directories no run record proves, fewer than the {listed} {LIST} counts "
                         f"(the list only shrinks: write it again, --update)")
    for f in fails:
        print("FAIL dirs-read: " + f)
    total = sum(len(v) for v in unproved.values())
    print(f"dirs-read: {n_proved + n_excepted + total} directories of programs or expectations ({how}), {n_proved} proved "
          f"by their suite's run record, {n_excepted} recorded not runnable, {total} unproved as {LIST} counts them by "
          f"suite; {len(fails)} failed")
    return 1 if fails else 0


def self_test():
    import shutil
    import tempfile
    here = os.path.abspath(__file__)
    prog = "object A { def main(args: Array[String]): Unit = println(42) }\n"
    row = lambda *names: "".join(f"{n}\tpass\t-\t\n" for n in names)
    listed = lambda *lines: HEADER + "".join(lines)
    cases = [
        # (what, files {path: text}, wanted: None for green, else a text the failure holds)
        ("a directory its suite's row names by its program", {"tests/one/A.scala": prog, f"{BOARD}/one.tsv": row("A")}, None),
        ("a nested directory its suite's row names by the case above it",
         {"tests/one/c/lib/A.scala": prog, f"{BOARD}/one.tsv": row("c")}, None),
        ("a directory a suite named after its own (one-more) names", {"tests/one/A.scala": prog, f"{BOARD}/one-more.tsv": row("A")}, None),
        ("a directory another suite's row names", {"tests/one/A.scala": prog, f"{BOARD}/two.tsv": row("A")},
         "tests/one: 1 directories of programs no run record proves"),
        ("a directory a script names in a comment, a string, a command that does not exist, and a declaration",
         {"tests/one/A.scala": prog, "tests/all.sh": "suite one ./tests/one.sh\n",
          "tests/one.sh": "#!/usr/bin/env bash\n# dirs-read: reads tests/one through d\ntrue # tests/one/A.scala\n"
                          "echo tests/one/A.scala\ndoes-not-exist tests/one/A.scala\n"},
         "tests/one: 1 directories of programs no run record proves"),
        ("an unproved directory its suite's count holds", {"tests/one/A.scala": prog, LIST: listed(f"one\t1\tno record\t{PART}\n")}, None),
        ("one unproved directory more than its suite's count",
         {"tests/one/A.scala": prog, "tests/one/b/B.scala": prog, LIST: listed(f"one\t1\tno record\t{PART}\n")},
         "tests/one: 2 directories no run record proves, tests/support/dirs-unproven.txt counts 1: tests/one tests/one/b"),
        ("one fewer than its suite's count", {"tests/one/A.scala": prog, LIST: listed(f"one\t2\tno record\t{PART}\n")},
         "fewer than the 2 tests/support/dirs-unproven.txt counts"),
        ("a suite counted twice", {"tests/one/A.scala": prog, LIST: listed(f"one\t1\tno record\t{PART}\n", f"one\t1\tno record\t{PART}\n")},
         "not `<suite>\\t<count>\\t<kind>\\t<part>` once a suite"),
        ("a program recorded not runnable, the directories under it too",
         {"tests/one/p/A.scala": prog, "tests/one/p/q/B.scala": prog, NOT_RUNNABLE: "one/p\tits reason\n"}, None),
        ("a directory beside the one recorded not runnable", {"tests/one/p/A.scala": prog, "tests/one/r/B.scala": prog, NOT_RUNNABLE: "one/p\tits reason\n"},
         "tests/one: 1 directories of programs no run record proves"),
        ("a directory its suite's rows `x@1` and `x@8/js` name by their test",
         {"tests/one/x/use/A.scala": prog, f"{BOARD}/one.tsv": row("x@1", "x@8/js")}, None),
        ("a directory below its top a row `p/q@1/js` names by its path",
         {"tests/one/p/q/A.scala": prog, f"{BOARD}/one.tsv": row("p/q@1/js")}, None),
        ("a directory its suite's row `x@js-std` names by its test on a leg",
         {"tests/one/x/A.scala": prog, f"{BOARD}/one.tsv": row("x@js-std")}, None),
        ("a directory below a test's directory a row `p/q@1/js` names by the test's path (an ancestor)",
         {"tests/one/p/q/js/Main.scala": prog, f"{BOARD}/one.tsv": row("p/q@1/js")}, None),
        ("an unrun directory p/r beside the test p/q a row `p/q@1/js` names by its path",
         {"tests/one/p/q/A.scala": prog, "tests/one/p/r/B.scala": prog, f"{BOARD}/one.tsv": row("p/q@1/js")},
         "tests/one: 1 directories of programs no run record proves, and tests/support/dirs-unproven.txt has no line for it: tests/one/p/r"),
        ("a program whose name holds an `@`, which its row `hello@world` names whole",
         {"tests/one/hello@world.scala": prog, f"{BOARD}/one.tsv": row("hello@world")}, None),
        ("an unrun directory hello beside the program hello@world, which its row names whole",
         {"tests/one/hello@world.scala": prog, "tests/one/hello/B.scala": prog, f"{BOARD}/one.tsv": row("hello@world")},
         "tests/one: 1 directories of programs no run record proves, and tests/support/dirs-unproven.txt has no line for it: tests/one/hello"),
        ("an unrun directory js named as the leg of a row `x@8/js`",
         {"tests/one/x/A.scala": prog, "tests/one/js/B.scala": prog, f"{BOARD}/one.tsv": row("x@8/js")},
         "tests/one: 1 directories of programs no run record proves, and tests/support/dirs-unproven.txt has no line for it: tests/one/js"),
        ("an unrun directory x beside a row `xy@1` of the directory xy",
         {"tests/one/x/A.scala": prog, "tests/one/xy/B.scala": prog, f"{BOARD}/one.tsv": row("xy@1")},
         "tests/one: 1 directories of programs no run record proves, and tests/support/dirs-unproven.txt has no line for it: tests/one/x"),
        ("a directory whose test no row names, beside one a row `y@1` names",
         {"tests/one/x/A.scala": prog, "tests/one/y/B.scala": prog, f"{BOARD}/one.tsv": row("y@1")},
         "tests/one: 1 directories of programs no run record proves, and tests/support/dirs-unproven.txt has no line for it: tests/one/x"),
        ("a row `z@1` whose test names no directory of its suite, beside a row that proves",
         {"tests/one/x/A.scala": prog, f"{BOARD}/one.tsv": row("x@1", "z@1/js")},
         "tests/board/suites/one.tsv: the row `z@1/js` names the test `z`, which names no directory of tests/one", "refused"),
        ("a line declared by hand written over with another kind",
         {"tests/one/A.scala": prog, LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"one\t1\tno record\tits ending\n")},
         "one's line is of the kind `no record` and the part `its ending`, where its declaration by hand says `rows`"),
        ("a line declared by hand written over with another part",
         {"tests/one/A.scala": prog, LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"one\t1\trows\t{PART}: x\n")},
         "where its declaration by hand says `rows` and `its ending`"),
        ("a declaration by hand above another suite's line",
         {"tests/one/A.scala": prog, "tests/two/B.scala": prog,
          LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"two\t1\tno record\t{PART}: y\n", f"one\t1\trows\tits ending\n")},
         "the declaration by hand of one stands above no line of one"),
        ("a declaration by hand above no line, the list's last",
         {"tests/one/A.scala": prog, LIST: listed(f"one\t1\trows\tits ending\n", f"# by hand: one\trows\tits ending\tits why\n")},
         "the declaration by hand of one stands above no line of one"),
        ("a declaration by hand of what the check computes now, its suite's board attached",
         {"tests/one/A.scala": prog, f"{BOARD}/one.tsv": row("B"),
          LIST: listed(f"# by hand: one\trows\t{computed_part('rows')}\tits why\n", f"one\t1\trows\t{computed_part('rows')}\n")},
         "one's declaration by hand is what the check computes now (rows, ", "refused"),
        ("a declaration by hand of three fields, its why missing",
         {"tests/one/A.scala": prog, LIST: listed(f"# by hand: one\trows\tits ending\n", f"one\t1\trows\tits ending\n")},
         "not `# by hand: <suite>\\t<kind>\\t<part>\\t<why>`: # by hand: one", "malformed"),
        ("a declaration by hand of `no record` the check computes now, its suite with no board",
         {"tests/one/A.scala": prog,
          LIST: listed(f"# by hand: one\tno record\t{computed_part('no record')}\tits why\n", f"one\t1\tno record\t{computed_part('no record')}\n")},
         "one's declaration by hand is what the check computes now (no record, ", "refused"),
        ("a line declared by hand, which --update keeps",
         {"tests/one/A.scala": prog, LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"one\t1\trows\tits ending\n")},
         None, "keeps", "# by hand: one\trows\tits ending\tits why\none\t1\trows\tits ending\n"),
        ("a line declared by hand, one directory more than its line, whose --update writes the new number alone",
         {"tests/one/A.scala": prog, "tests/one/b/B.scala": prog,
          LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"one\t1\trows\tits ending\n")},
         "tests/one: 2 directories no run record proves", "keeps", "# by hand: one\trows\tits ending\tits why\none\t2\trows\tits ending\n"),
        ("a line declared by hand of a suite with no unproved directory left, whose --update drops both",
         {"tests/one/A.scala": prog, f"{BOARD}/one.tsv": row("A"),
          LIST: listed(f"# by hand: one\trows\tits ending\tits why\n", f"one\t1\trows\tits ending\n")},
         "fewer than the 1", "keeps", ""),
    ]
    wrong, red, green = [], 0, 0
    for what, files, wanted, *why in cases:
        d = tempfile.mkdtemp(prefix="dirs-read-self-test.")
        try:
            for path, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
                with open(os.path.join(d, path), "w") as fh:
                    fh.write(text)
            os.makedirs(os.path.join(d, "tests", "support"), exist_ok=True)
            shutil.copy(here, os.path.join(d, "tests", "support"))
            shutil.copy(os.path.join(os.path.dirname(here), "tree_files.py"), os.path.join(d, "tests", "support"))
            subprocess.run(["git", "init", "-q"], cwd=d, check=True)
            subprocess.run(["git", "add", "-A"], cwd=d, check=True)
            r = subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=d, capture_output=True, text=True, timeout=60)
            out = r.stdout + r.stderr
            if wanted is None:
                green += 1
                if r.returncode != 0:
                    wrong.append(f"{what}: exit {r.returncode}: {out.strip()}")
            else:
                red += 1
                if r.returncode != 1 or wanted not in out:
                    wrong.append(f"{what}: exit {r.returncode}: {out.strip()}")
            # a refused row: --update writes the list and the refusal stands, by name
            if why == ["refused"]:
                u = subprocess.run([sys.executable, "tests/support/dirs_read.py", "--update"], cwd=d, capture_output=True, text=True, timeout=60)
                again = subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=d, capture_output=True, text=True, timeout=60)
                red += 2
                if u.returncode != 1 or wanted not in u.stdout:
                    wrong.append(f"{what}, its --update: exit {u.returncode}: {u.stdout.strip()}")
                if again.returncode != 1 or wanted not in again.stdout:
                    wrong.append(f"{what}, after --update: exit {again.returncode}: {again.stdout.strip()}")
            # a malformed declaration: --update refuses it by name before writing, the list's bytes kept, and the check
            # after it is still red
            if why[:1] == ["malformed"]:
                with open(os.path.join(d, LIST), "rb") as fh:
                    before = fh.read()
                u = subprocess.run([sys.executable, "tests/support/dirs_read.py", "--update"], cwd=d, capture_output=True, text=True, timeout=60)
                with open(os.path.join(d, LIST), "rb") as fh:
                    after = fh.read()
                again = subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=d, capture_output=True, text=True, timeout=60)
                red += 3
                if u.returncode != 1 or wanted not in u.stdout:
                    wrong.append(f"{what}, its --update: exit {u.returncode}: {u.stdout.strip()}")
                if after != before:
                    wrong.append(f"{what}, its --update wrote the list: {after.decode('utf-8', 'replace')[-200:]!r}")
                if again.returncode != 1 or wanted not in again.stdout:
                    wrong.append(f"{what}, after --update: exit {again.returncode}: {again.stdout.strip()}")
            # a declaration by hand: --update keeps it with its kind and part and writes the number alone, the list then
            # exactly the header and the wanted lines, and the check after it passes
            if why[:1] == ["keeps"]:
                u = subprocess.run([sys.executable, "tests/support/dirs_read.py", "--update"], cwd=d, capture_output=True, text=True, timeout=60)
                again = subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=d, capture_output=True, text=True, timeout=60)
                with open(os.path.join(d, LIST), encoding="utf-8") as fh:
                    written = fh.read()
                green += 1
                if u.returncode != 0 or again.returncode != 0 or written != HEADER + why[1]:
                    wrong.append(f"{what}, the list written by --update: exit {u.returncode} then {again.returncode}: "
                                 f"{written[len(HEADER):]!r}")
            # --update writes the list the tree then holds to: the check after it passes (not for a refused row, which
            # no list holds)
            elif wanted is not None and "count" not in what and "twice" not in what and why not in (["refused"], ["malformed"]):
                u = subprocess.run([sys.executable, "tests/support/dirs_read.py", "--update"], cwd=d, capture_output=True, text=True, timeout=60)
                again = subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=d, capture_output=True, text=True, timeout=60)
                green += 1
                if u.returncode != 0 or again.returncode != 0:
                    wrong.append(f"{what}, the list written by --update: exit {u.returncode} then {again.returncode}: {again.stdout.strip()}")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # The same tree in a repository and shipped without one (its archive extracted, a machine's sync): the same census;
    # a program directory the repository does not track is red by name in the repository, and red by name in the tree
    # a machine's sync makes of that worktree (its untracked files shipped), where the walk counts it.
    import io
    import zipfile
    prog_files = {"tests/one/A.scala": prog, "tests/one/c/B.scala": prog, f"{BOARD}/one.tsv": row("A"),
                  LIST: listed(f"one\t1\tno record\t{PART}\n")}
    d = tempfile.mkdtemp(prefix="dirs-read-self-test.")
    try:
        repo, shipped, synced = (os.path.join(d, n) for n in ("repo", "shipped", "synced"))
        for path, text in prog_files.items():
            os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
            with open(os.path.join(repo, path), "w") as fh:
                fh.write(text)
        os.makedirs(os.path.join(repo, "tests", "support"), exist_ok=True)
        shutil.copy(here, os.path.join(repo, "tests", "support"))
        shutil.copy(os.path.join(os.path.dirname(here), "tree_files.py"), os.path.join(repo, "tests", "support"))
        cfg = ["-c", "user.name=dirs-read", "-c", "user.email=dirs-read@localhost", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "-A"], [*cfg, "commit", "-q", "-m", "the tree"]):
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
        archive = subprocess.run(["git", "archive", "--format=zip", "HEAD"], cwd=repo, check=True, capture_output=True).stdout
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            z.extractall(shipped)
        run = lambda where: subprocess.run([sys.executable, "tests/support/dirs_read.py"], cwd=where, capture_output=True, text=True, timeout=60)
        a, b = run(repo), run(shipped)
        census_line = lambda r: re.sub(r" \((?:the repository's tracked files|a walk of a tree with no repository of its own)\)", "", r.stdout.strip().splitlines()[-1])
        green += 1
        if a.returncode != 0 or b.returncode != 0 or census_line(a) != census_line(b) or "a walk" not in b.stdout:
            wrong.append(f"the census in a repository and in its archive with no repository: exit {a.returncode} then {b.returncode}: "
                         f"{a.stdout.strip()} | {b.stdout.strip()}")
        os.makedirs(os.path.join(repo, "tests", "one", "new"))
        with open(os.path.join(repo, "tests", "one", "new", "C.scala"), "w") as fh:
            fh.write(prog)
        r = run(repo)
        red += 1
        if r.returncode != 1 or "which a machine's tree holds and counts (tests/gate-agent/sync.sh ships them): tests/one/new/C.scala" not in r.stdout:
            wrong.append(f"an untracked program directory in a repository: exit {r.returncode}: {r.stdout.strip()}")
        shutil.copytree(repo, synced, ignore=shutil.ignore_patterns(".git"))
        r = run(synced)
        red += 1
        if r.returncode != 1 or "tests/one: 2 directories no run record proves, tests/support/dirs-unproven.txt counts 1" not in r.stdout:
            wrong.append(f"the untracked program directory in the tree a machine's sync makes: exit {r.returncode}: {r.stdout.strip()}")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for w in wrong:
        print("FAIL dirs-read self-test: " + w)
    print(f"dirs-read self-test: {len(wrong)} failed; plants: red {red}, green {green}")
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if sys.argv[1:] not in ([], ["--update"]):
        print("usage: tests/support/dirs_read.py [--update | --self-test]", file=sys.stderr)
        sys.exit(2)
    sys.exit(check(update=sys.argv[1:] == ["--update"]))
