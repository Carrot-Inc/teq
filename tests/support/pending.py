#!/usr/bin/env python3
"""The lists of the tests expected to fail, one per suite: tests/pending/<suite>.txt, a test a line, sorted, after
a tab the first line of its difference when the line was written. Only the name is compared unless the runner
asks to refresh signal notes.

A run of a suite is held to its list: it fails when a listed test passes (the line goes: a list only shrinks)
and when an unlisted test fails; and to the suite's board list (below): without --update or --add, it fails when a
test it names (judged, skipped or held to the suite's own lists) has no row there, a test the tree gained that no
--update recorded, listed or not (`unrecorded`; a suite under --fails-only keeps no row of a pass and is not held to
it). Every runner calls this with what it ran and what failed:

  python3 tests/support/pending.py <suite> <results> [--update] [--add] [--refresh-signals] [--bound] [--partial [--inventory=<file>]]

<results> has a line per test of the run: `pass <name>`, `fail <name>` and, after a tab, the first line of the
difference, `skip <name>` and, after a tab, why the run did not judge it (another system's, a jar not in the
cache), or `known <name>` and, after a tab, the first line of a failure the suite holds to a list of its own checks
(tests/modules/known.txt and deferred.txt) instead of this one. A test has one outcome: a failure, then a skip,
then a pass. A skipped test is not run: it is in no count of passes or failures, and its place in the list stands
(it is never fixed, never taken out). A `known` one is a failure on the board and in no count of passes, and this
list neither holds it nor takes it in. --update takes out of the list the tests that pass now. With
--refresh-signals a listed failure's differing signal note also needs --update, which refreshes it. A test
that fails unlisted still fails the run. With --bound (a suite whose notes say what each test did: tests/run.sh --dir,
its kind, exit and the digest of its whole observation) a listed failure is held to its note: one that fails another
way fails the run until --update binds it anew, said test by test; a note that is no kind (a tool that cannot start,
an expectation missing) fails the run whether listed or not, and neither --update nor --add writes it. --add also writes the unlisted failures in, for
the part that brings the tests into the tree; it is never the answer to a test that stopped passing. --fails-only is for a
suite that names its failures alone (tests/support/pending.sh, said_fail): a listed check leaves the list only where
a line names it passing (`pass <name>`, said_pass); one named neither failing, skipped nor passing is unaccounted:
the run fails on it and no --update takes it out (an aggregate count names no check, and an empty or cut results
file is no evidence that anything ran); --passed=<n> is its count of the checks that passed, for the board. --partial is for one piece of a
suite run in pieces: the board's list keeps the rows of the tests the piece did not run.

A deleted test's entry: a name the list or the board's list holds that no test of the run is (a whole run, which
judges every test of its suite, its skips included), or, for a piece given --inventory=<file> (every test of its
suite, a name a line), no test of that inventory. Without --update or --add it fails the run, named, with the
command that names it without a run (tests/support/stale_entries.py); under either it leaves both lists, said. A
piece without an inventory cannot tell another piece's test from a deleted one, and keeps them; so does one given an
inventory for a test that it holds and this piece did not judge. A suite under --fails-only is not read so: its
unaccounted names are its own check.

Under --update or --add a run that is then the list's also writes tests/board/suites/<suite>.tsv, the suite's
row of the board (tests/board/board.py): test, verdict (pass, fail, cannot run for a skipped one), the first
line. A test skipped as another system's is `cannot run` with that reason: no other machine's verdict is copied
into this one's list. `passing <suite>` prints the tests that list
says pass, for the scripts that run over what a suite passes (tests/jvm-watch.sh); `listed <suite> <name>`
writes a new test into that list as passing, at its place, for the script that brings a case it has just run
(tests/prop-known.sh).

The exit status is 0 when the run is the list's, 1 when not, 2 for a command it cannot read.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(REPO, "tests", "pending")


# A stack's overflow, said with the count the program printed after it, the frames it reached, which the machine's
# stack sets (node's own stack, which its version moves: 7373 on node 25, 7840 on node 22; a JVM's -Xss). A note
# keeps the words and drops that bare count at its end, so that no machine's number is written into a list; any
# other text after them (where a macro's overflow was called) stays.
MACHINE_TAILS = [re.compile(r"(Maximum call stack size exceeded) \d+$"), re.compile(r"(java\.lang\.StackOverflowError) \d+$")]


def clean(note):
    """A note as a list keeps it: one line, no control character (a program's output may hold any byte, and a
    list is read and compared as text), and no machine's number after a stack's overflow (MACHINE_TAILS)."""
    text = " ".join("".join(c if c >= " " and c != "\x7f" else " " for c in str(note)).split())
    for rx in MACHINE_TAILS:
        text = rx.sub(r"\1", text)
    return text


def path(suite):
    return os.path.join(DIR, suite + ".txt")


def read(suite):
    """The suite's list: name -> note. A suite without a file expects no failure."""
    out = {}
    if os.path.exists(path(suite)):
        with open(path(suite), encoding="utf-8") as fh:
            for line in fh:
                line = line.rstrip("\n")
                if not line or line.startswith("#"):
                    continue
                name, _, note = line.partition("\t")
                out[name] = note
    return out


def write(suite, listed):
    os.makedirs(DIR, exist_ok=True)
    with open(path(suite), "w", encoding="utf-8") as fh:
        for name in sorted(listed):
            note = clean(listed[name])
            fh.write(name + ("\t" + note if note else "") + "\n")


def board_list(suite):
    return os.path.join(REPO, "tests", "board", "suites", suite + ".tsv")


def board_rows(suite):
    """The tests the suite's board list has a row for."""
    out = set()
    if os.path.exists(board_list(suite)):
        with open(board_list(suite), encoding="utf-8") as fh:
            for line in fh:
                if line.strip() and not line.startswith("#"):
                    out.add(line.split("\t")[0])
    return out


def passing(suite):
    """The tests the suite's board list says pass, in its order."""
    out = []
    if os.path.exists(board_list(suite)):
        with open(board_list(suite), encoding="utf-8") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if not line.startswith("#") and len(parts) > 1 and parts[1] == "pass":
                    out.append(parts[0])
    return out


def write_board_list(suite, ran, failing, skipped, passed=None, partial=False, known=None, keep=None):
    """The suite's list for the board: every test of the run with its verdict, a skipped one `cannot run` with why
    it did not run (another system's included: no earlier machine's line is kept), a `known` one `fail`.
    `passed`: for a suite that names its failures alone, how many checks it counted as passed, kept on a line
    `# passed <n>` in the place of their rows."""
    known = known or {}
    old = {}
    if os.path.exists(board_list(suite)):
        with open(board_list(suite), encoding="utf-8") as fh:
            for line in fh:
                if not line.startswith("#") and line.strip():
                    old[line.split("\t")[0]] = line.rstrip("\n")
    # a piece of a suite keeps the rows of the tests the other pieces run (those of its inventory, given one)
    rows = {n: r for n, r in old.items() if keep is None or n in keep} if partial else {}
    for n in ran:
        note = clean(failing.get(n, ""))
        rows[n] = f"{n}\t{'fail' if n in failing else 'pass'}\t-\t{note}"
    for n, why in known.items():
        rows[n] = f"{n}\tfail\t-\t{clean(why)}"
    for n, why in skipped.items():
        rows[n] = f"{n}\tcannot run\t-\t{clean(why)}"
    os.makedirs(os.path.dirname(board_list(suite)), exist_ok=True)
    with open(board_list(suite), "w", encoding="utf-8") as fh:
        fh.write("# test\tverdict\tthe other ways\tthe first line of the difference\n")
        if passed is not None:
            fh.write(f"# passed\t{passed}\n")
        for n in sorted(rows):
            if passed is None or "\tpass\t" not in rows[n]:
                fh.write(rows[n] + "\n")


# A bound suite's note (tests/run.sh --dir's `observation`): the kind, the exit, the digest of the whole observation.
BOUND = re.compile(r"(?:wrong output|refused|crashed|timed out), exit -?[0-9]+, observation [0-9a-f]{12}")
# A note that is no kind: a tool that could not start, an expectation missing. Never a listed failure.
NO_KIND = re.compile(r"cannot start\b|no expectation\b")


def hold(suite, ran, failing, update=False, add=False, out=None, marks=0, known=(), skipped=0, refresh_signals=False, bound=False):
    """Holds a run to the suite's list. `ran`: the names the run judged; `failing`: of them, those that failed,
    each with the first line of its difference. Whether the run is the list's, after what --update and --add
    changed. `marks`: how many of those that did not fail are no pass either (the board's `marks` verdict), for
    the count the last line gives. `known`: the names whose failure the suite holds to a list of its own checks:
    no name of this list's (a listed one is fixed here, its failure now the other list's), no pass. `skipped`: how
    many tests did not run, counted apart. `bound`: each listed failure is held to its note, what it did (BOUND): a
    listed test failing another way, or listed without such a note, fails the run, and --update binds it anew, each
    said; a failure whose note is no kind (NO_KIND) fails the run, listed or not, and no flag writes it."""
    listed = read(suite)
    fixed = sorted(n for n in listed if (n in ran and n not in failing) or n in known)
    no_kind = sorted(n for n in failing if bound and NO_KIND.match(str(failing[n])))
    new = sorted(n for n in failing if n not in listed and n not in no_kind)
    another = sorted(n for n in failing if bound and n in listed and n not in no_kind and listed[n] != failing[n])
    signals = []
    if refresh_signals:
        signals = sorted(n for n, note in failing.items()
                         if n in listed and listed[n] != note and re.fullmatch(r"signal SIG[A-Z0-9]+(?:[+-][0-9]+)?", note))
    changed = False
    if update and fixed:
        for n in fixed:
            del listed[n]
        print(f"{suite}: {len(fixed)} pass now and left tests/pending/{suite}.txt: {' '.join(fixed[:20])}{' ...' if len(fixed) > 20 else ''}", file=out)
        fixed, changed = [], True
    if signals:
        names = " ".join(signals)
        if update:
            for n in signals:
                listed[n] = failing[n]
            print(f"{suite}: refreshed signal notes in tests/pending/{suite}.txt for {len(signals)}: {names}", file=out)
            signals, changed = [], True
        else:
            print(f"{suite}: signal notes differ in tests/pending/{suite}.txt for {len(signals)} (refresh them: --update): {names}", file=out)
    if another:
        if update:
            for n in another:
                print(f"{suite}: bound anew in tests/pending/{suite}.txt: {n}: {listed[n]} -> {failing[n]}", file=out)
                listed[n] = failing[n]
            another, changed = [], True
        else:
            print(f"{suite}: {len(another)} listed in tests/pending/{suite}.txt fail another way (bind them anew: --update):", file=out)
            for n in another[:40]:
                print(f"  {n}\tlisted: {listed[n]}\tnow: {failing[n]}", file=out)
    if no_kind:
        print(f"{suite}: {len(no_kind)} failed as no kind a list takes (never written by --update or --add):", file=out)
        for n in no_kind[:40]:
            print(f"  {n}\t{failing[n]}", file=out)
    if add and new:
        for n in new:
            listed[n] = failing[n]
        print(f"{suite}: {len(new)} failing tests written into tests/pending/{suite}.txt", file=out)
        new, changed = [], True
    if changed or ((update or add) and not os.path.exists(path(suite))):
        write(suite, listed)
    if fixed:
        print(f"{suite}: {len(fixed)} listed in tests/pending/{suite}.txt pass now (take them out: --update): {' '.join(fixed[:40])}{' ...' if len(fixed) > 40 else ''}", file=out)
    if new:
        print(f"{suite}: {len(new)} fail and are not in tests/pending/{suite}.txt:", file=out)
        for n in new[:40]:
            print(f"  {n}\t{' '.join(str(failing[n]).split())[:200]}", file=out)
        if len(new) > 40:
            print(f"  ... and {len(new) - 40} more", file=out)
    still = len([n for n in listed if n in failing])
    if not fixed and not new and not signals and not another and not no_kind:
        print(f"{suite}: {len(ran) - len(failing) - marks} pass, " + (f"{marks} by marks alone, " if marks else "") + f"{still} fail as tests/pending/{suite}.txt lists"
              + (f", {len(known)} fail as the suite's own lists of checks hold them" if known else "")
              + (f", {skipped} not run" if skipped else ""), file=out)
    return not fixed and not new and not signals and not another and not no_kind


def drop_stale(suite, speaks, update=False, add=False, partial=False, out=None):
    """The names of the suite's pending list and board list that no test in `speaks` is (the tests a whole run judged,
    or a piece's inventory): a deleted test's entry. Under --update or --add they leave both lists, said (the board
    list's rows when it is written); without, they are printed. Whether the lists name none, or were cleared."""
    listed_now = read(suite)
    gone = sorted((set(listed_now) | board_rows(suite)) - set(speaks))
    if not gone:
        return True
    what = "of the suite's inventory" if partial else "of this run"
    shown = " ".join(gone[:40]) + (" ..." if len(gone) > 40 else "")
    if update or add:
        if set(gone) & set(listed_now):
            write(suite, {n: v for n, v in listed_now.items() if n not in gone})
        print(f"{suite}: {len(gone)} left tests/pending/{suite}.txt and its board list, no test {what}: {shown}", file=out)
        return True
    print(f"{suite}: {len(gone)} in tests/pending/{suite}.txt or its board list, no test {what} (a deleted test's entry; "
          f"the suite's run with --update takes it out, `python3 tests/support/stale_entries.py {suite}` names it): {shown}", file=out)
    return False


def unrecorded(suite, names, out=None):
    """The tests of a run with no row in the suite's board list (tests/board/suites/<suite>.tsv), printed with
    their names: a test the tree gained that no --update recorded, whether the pending list names it or not (only
    a run under --update or --add writes the board's rows). Whether every test of the run has its row."""
    rows = set()
    if os.path.exists(board_list(suite)):
        with open(board_list(suite), encoding="utf-8") as fh:
            rows = {l.split("\t")[0] for l in fh if l.strip() and not l.startswith("#")}
    missing = sorted(n for n in names if n not in rows)
    if missing:
        print(f"{suite}: no row in tests/board/suites/{suite}.tsv for {len(missing)} of the run's tests (record them: --update): {' '.join(missing[:40])}{' ...' if len(missing) > 40 else ''}", file=out)
    return not missing


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = [a for a in argv if a.startswith("--")]
    if len(args) == 2 and args[0] == "passing" and not flags:
        print("\n".join(passing(args[1])))
        return 0
    if len(args) == 3 and args[0] == "listed" and not flags:
        suite, name = args[1], args[2]
        lines = []
        if os.path.exists(board_list(suite)):
            with open(board_list(suite), encoding="utf-8") as fh:
                lines = [l.rstrip("\n") for l in fh]
        head = [l for l in lines if l.startswith("#")]
        rows = {l.split("\t")[0]: l for l in lines if l and not l.startswith("#")}
        rows.setdefault(name, f"{name}\tpass\t-\t")
        os.makedirs(os.path.dirname(board_list(suite)), exist_ok=True)
        with open(board_list(suite), "w", encoding="utf-8") as fh:
            fh.write("\n".join(head + [rows[n] for n in sorted(rows)]) + "\n")
        return 0
    passed = next((int(f.split("=", 1)[1]) for f in flags if f.startswith("--passed=")), None)
    inventory_file = next((f.split("=", 1)[1] for f in flags if f.startswith("--inventory=")), None)
    flags = [f for f in flags if not f.startswith("--passed=") and not f.startswith("--inventory=")]
    if len(args) != 2 or any(f not in ("--update", "--add", "--fails-only", "--partial", "--refresh-signals", "--bound") for f in flags):
        print(__doc__, file=sys.stderr)
        return 2
    suite, results = args
    ran, failing, skipped, known = set(), {}, {}, {}
    with open(results, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            head, _, note = line.partition("\t")
            verdict, _, name = head.partition(" ")
            if verdict not in ("pass", "fail", "skip", "known") or not name:
                print(f"pending.py: a line that is none of `pass <name>`, `fail <name>`, `skip <name>`, `known <name>`: {line[:120]}", file=sys.stderr)
                return 2
            if verdict == "skip":
                skipped.setdefault(name, note)
            elif verdict == "known":
                known.setdefault(name, note)
            else:
                ran.add(name)
                if verdict == "fail":
                    failing.setdefault(name, note)
    # one outcome a test: a failure (this list's), then a failure the suite holds to its own lists, then a skip
    # (not run), then a pass
    for name in failing:
        known.pop(name, None)
        skipped.pop(name, None)
    for name in known:
        skipped.pop(name, None)
        ran.discard(name)
    for name in skipped:
        ran.discard(name)
    unaccounted = []
    if "--fails-only" in flags:
        # a suite that names its failures alone: a listed check leaves the list by a line naming it passing alone; one
        # named neither failing, skipped nor passing is unaccounted, the run's failure, kept on the list
        unaccounted = sorted(set(read(suite)) - ran - set(skipped) - set(known))
    update, add = "--update" in flags, "--add" in flags
    # A listed test or a board row that no test of the run (a whole run) or of the suite's inventory (a piece given
    # --inventory) is: a deleted test's entry. Under --update or --add it leaves both lists, said; without, it fails
    # the run, named. A piece without an inventory cannot tell, and keeps them. A test the inventory holds that this
    # piece did not judge is another piece's: kept.
    partial = "--partial" in flags
    judged = ran | set(failing) | set(skipped) | set(known)
    if partial and inventory_file is not None:
        with open(inventory_file, encoding="utf-8") as fh:
            speaks = {l.strip() for l in fh if l.strip() and not l.startswith("#")} | judged
    else:
        speaks = None if partial else judged
    stale = "--fails-only" not in flags and speaks is not None and not drop_stale(suite, speaks, update, add, partial)
    held = hold(suite, ran, failing, update, add, known=known, skipped=len(skipped), refresh_signals="--refresh-signals" in flags,
                bound="--bound" in flags)
    if "--fails-only" not in flags and not (update or add):
        held = unrecorded(suite, ran | set(failing) | set(skipped) | set(known)) and held
    if unaccounted:
        print(f"{suite}: {len(unaccounted)} listed in tests/pending/{suite}.txt named neither failing, skipped nor passing (kept: no line names its check passing): {' '.join(unaccounted[:40])}{' ...' if len(unaccounted) > 40 else ''}")
        held = False
    if stale:
        held = False
    if held and (update or add):
        write_board_list(suite, ran, failing, skipped, passed, partial, known, keep=speaks)
    return 0 if held else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
