"""Programs run on scalac 3.8.4 and on teq's four legs, as the records a recorded table (recorded_table.py) holds.

A table module gives its groups of cells and, for a group, the source: its files, its main object, and the line of
each cell's own expression (its `owners`, a file's name and line to the cell). A program prints `<cell>\t<value>`
lines, a line a cell. A program of one WHOLE cell is judged by its whole output. Where a build refuses, each cell
an error falls on is `refused` (its error diagnostics as JSON), and the other cells are built again and run.

WHOSE END IT IS DECIDES:
- the ORACLE's (scalac's) or the HARNESS's failure FAILS THE RUN, a ValueError. That is a timeout, a signal, a
  command that cannot run or is not found, an error outside every cell, a run that exits other than 0, and a line
  missing, doubled, malformed or of no cell;
- the COMPILER UNDER TEST's own end is each of its cells' RESULT, unequal to scalac's and listed by kind: `timed out`,
  `signal`, `panic`, `build failed` (no diagnostic), `run failed`; and, of its output, `no line`, `printed twice` and
  `stray output`.
A refusal is judged by tests/board/dotty.py's `held_to_oracle`, called."""
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
import dotty  # noqa: E402  (the tree's judge of a refusal; it puts tests/scala3-typing on the path)
from harness import scalac_diagnostics  # noqa: E402

LEGS = ("jvm", "interp", "js", "js-sl")
# The one bound of a command, in seconds: generous, so that load does not make a cell.
BOUND = 240
HARNESS_EXITS = (125, 126, 127)  # timeout(1)'s own failure, a command that cannot run, a command not found


@dataclass(frozen=True)
class Source:
    files: dict  # file name -> text
    owners: dict = field(default_factory=dict)  # (file name, line) -> cell
    main: str = "Main"
    whole: bool = False  # one cell, judged by the program's whole output
    # For a `products@N` leg: the files of each module in build order, each built with --products against the ones
    # before it, at N workers (one module of every file where it is empty).
    modules: tuple = ()


def owning(cell, files):
    """Owners that give every line of `files` to `cell`: a program of one cell."""
    return {(name, i + 1): cell for name, text in files.items() for i in range(text.count("\n") + 1)}


def own_end(code, stderr=""):
    """The compiler under test's own end of a process, or None."""
    if code in (124, 137):
        return "timed out"
    if code < 0 or code > 128:
        return "signal"
    if code == 101 and "panicked" in stderr:
        return "panic"
    return None


def command(args, directory, stage, bound=BOUND):
    proc = subprocess.run(["timeout", "-k", "10", str(bound), *map(str, args)], cwd=directory, text=True,
                          capture_output=True)
    for suffix, data in (("out", proc.stdout), ("err", proc.stderr), ("exit", str(proc.returncode))):
        (directory / f"{stage}.{suffix}").write_text(data)
    return proc


def errors_of(directory, leg, stderr, record="diagnostics.jsonl"):
    """A build's error diagnostics: scalac's boxes as the tree's judge reads them, teq's `--diagnostics` records."""
    if leg == "scalac":
        return [{"severity": s, "file": f, "line": l, "column": c, "message": list(m)}
                for s, f, l, c, m in scalac_diagnostics(stderr) if s == "error"]
    path = directory / record
    if not path.is_file():
        raise ValueError(f"{directory}: no diagnostics record")
    return [d for d in map(json.loads, path.read_text().splitlines()) if d.get("severity") == "error"]


def build_end(leg, code, stderr, errors, owners, names, where):
    """A build's end: {cell: (status, output)} for each cell it ends (refused, or the compiler's own end); the cells
    it leaves out go on to be run."""
    if code in HARNESS_EXITS:
        raise ValueError(f"{where}: {leg} build could not run (exit {code}): {stderr[-500:]}")
    end = own_end(code, stderr)
    if end:
        if leg == "scalac":
            raise ValueError(f"{where}: the oracle's build ended: {end} (exit {code})")
        return {n: (end, "") for n in names}
    refused = {}
    for d in errors:
        cell = owners.get((os.path.basename(d.get("file") or ""), d.get("line")))
        if cell is None:
            if leg == "scalac":
                raise ValueError(f"{where}: scalac's error outside every cell: {d}")
            # A teq error outside every cell refuses each of the program's cells.
            for n in names:
                refused.setdefault(n, []).append(d)
        else:
            refused.setdefault(cell, []).append(d)
    if bool(code) != bool(refused):
        if leg == "scalac" or code == 0:
            raise ValueError(f"{where}: {leg} build exit {code} with {len(errors)} errors: {stderr[-500:]}")
        return {n: ("build failed", f"exit {code}") for n in names}
    return {n: ("refused", json.dumps(ds, sort_keys=True)) for n, ds in refused.items()}


def masked(text):
    """A run's output with each identity hash masked, by the board's own rule (dotty.py `MASK`): `[I@38bc8ab5` is
    `[I@<hash>` on both sides, as a run prints another each time."""
    return dotty.MASK.sub("@<hash>", text)


def run_end(leg, code, stdout, stderr, names, whole, where):
    """A run's end: {cell: (status, output)} for every cell run."""
    stdout = masked(stdout)
    if code in HARNESS_EXITS:
        raise ValueError(f"{where}: {leg} run could not start (exit {code}): {stderr[-500:]}")
    if code:
        if leg == "scalac":
            raise ValueError(f"{where}: the oracle's run exit {code}: {stderr[-500:]}")
        return {n: (own_end(code, stderr) or "run failed", f"exit {code}") for n in names}
    if whole:
        (name,) = names
        return {name: ("accepted", json.dumps(stdout.splitlines()))}
    seen, values, stray = Counter(), {}, False
    for line in stdout.splitlines():
        key, tab, value = line.partition("\t")
        if not tab or key not in names:
            stray = True
            continue
        seen[key] += 1
        values.setdefault(key, value)
    if leg == "scalac":
        if stray or any(seen[n] != 1 for n in names):
            raise ValueError(f"{where}: the oracle's lines: stray {stray}, counts {dict(seen)} for {sorted(names)}")
        return {n: ("accepted", values[n]) for n in names}
    out = {}
    for n in names:
        if stray:
            out[n] = ("stray output", "")
        elif seen[n] != 1:
            out[n] = ("no line" if seen[n] == 0 else "printed twice", "")
        else:
            out[n] = ("accepted", values[n])
    return out


def build_args(leg, files, binary, library, threads):
    extra = ["--threads", str(threads)] if threads else []
    if leg == "scalac":
        return ["scala-cli", "compile", "-S", "3.8.4", "--server=false", "--jvm", "system", "-color:never",
                *files, "-d", "classes"]
    if leg == "interp":
        return [binary, "interp", *files, "--diagnostics", "diagnostics.jsonl", *extra]
    if leg == "jvm":
        return [binary, "compiler", "build", *files, "--diagnostics", "diagnostics.jsonl", "--target", "jvm",
                "--classpath", library, "-o", "p.jar", *extra]
    return [binary, "compiler", "build", *files, "--diagnostics", "diagnostics.jsonl", "--target", "js", "-o", "p.js",
            *(["--std=scala-library"] if leg == "js-sl" else []), *extra]


def build_products(directory, src, binary, library, threads):
    """A `products@N` leg's build: each module with --products against the ones before it, at N workers. The first
    module that does not build gives the end; its diagnostics are read from its own record."""
    modules = src.modules or (tuple(src.files),)
    path = [library]
    for i, files in enumerate(modules):
        record = f"diagnostics{i}.jsonl"
        args = [binary, "compiler", "build", *files, "--diagnostics", record, "--target", "jvm",
                "--classpath", os.pathsep.join(path), "--products", f"m{i}", "--threads", str(threads)]
        proc = command(args, directory, f"build{i}")
        if proc.returncode:
            break
        path.insert(0, f"m{i}")
    return proc, record, os.pathsep.join(path)


def collect(root, leg, group, names, source, binary, library, threads=None):
    """{cell: (status, output)} of one group's cells on one leg. The cells are built; those a build refuses or ends
    are set aside and the rest built again, until a build refuses none (a later phase's errors show only once the
    earlier phase's are gone, scalac's refchecks among them); then the rest run. The interpreter builds and runs at
    once."""
    results, left = {}, list(names)
    for attempt in range(len(names) + 1):
        directory = root / leg / group / f"build{attempt}"
        directory.mkdir(parents=True)
        src = source(left)
        for name, text in src.files.items():
            (directory / name).write_text(text)
        if leg == "scalac":
            (directory / "classes").mkdir()
        where = f"{group} {leg} build{attempt}"
        if leg.startswith("products@"):
            proc, record, path = build_products(directory, src, binary, library, int(leg.split("@")[1]))
        else:
            proc, record = command(build_args(leg, list(src.files), binary, library, threads), directory, "build"), "diagnostics.jsonl"
        code = proc.returncode
        if code in HARNESS_EXITS or own_end(code, proc.stderr):
            return results | build_end(leg, code, proc.stderr, [], src.owners, left, where)
        errors = errors_of(directory, leg, proc.stderr, record)
        if leg == "interp" and not errors:
            return results | run_end(leg, code, proc.stdout, proc.stderr, left, src.whole, where)
        ended = build_end(leg, code, proc.stderr, errors, src.owners, left, where)
        results |= ended
        left = [n for n in left if n not in ended]
        if not left:
            return results
        if not ended:
            break
    else:
        raise ValueError(f"{group} {leg}: no build without refusals after {len(names) + 1} attempts")
    if leg in ("js", "js-sl"):
        args = ["node", "p.js"]
    elif leg.startswith("products@"):
        args = ["java", "-XX:-UsePerfData", "-Xverify:all", "-cp", path, src.main]
    else:
        classes, main = ("classes", src.main) if leg == "scalac" else ("p.jar", "TeqMain")
        args = ["java", "-XX:-UsePerfData", "-Xverify:all", "-cp", classes + os.pathsep + library, main]
    proc = command(args, directory, "run")
    return results | run_end(leg, proc.returncode, proc.stdout, proc.stderr, left, src.whole, f"{group} {leg} run")


def listed_row(row, oracle):
    """A difference's row on the pending list, bound to the scalac record it was listed against: a changed record
    gives another row, which recorded_table.py's check refuses on a listed cell (its "expected pending row")."""
    if row == "as scalac":
        return row
    digest = hashlib.sha256(json.dumps(list(oracle)).encode()).hexdigest()[:10]
    return f"{row}; scalac {digest}"


def verdict(oracle, actual):
    """`as scalac`, or the kind of a cell's difference: its row on the pending list."""
    if oracle[0] != actual[0]:
        if actual[0] == "accepted":
            return "accepted where scalac refuses"
        if actual[0] == "refused":
            return "refused where scalac accepts"
        return actual[0]
    if actual[0] == "refused":
        # The tree's judge, called: severity, file, line, column and the message's lines (dotty.py `comparable`).
        judged, _ = dotty.held_to_oracle("\0", {"diagnostics": json.loads(oracle[1])}, json.loads(actual[1]))
        return {"pass": "as scalac", "marks": "undecided"}.get(judged, "wrong refusal")
    return "as scalac" if oracle == actual else "wrong value"


def recorded(root, recording, expected, groups, source, binary, library, legs=LEGS, label="table", threads=None):
    """recorded_table.py's records of `groups`: (cell, leg, scalac's, observed, row) each. A group is (group, [cell])
    with `source` and `threads` for all, or (group, [cell], its source, its workers)."""
    from recorded_table import check_names
    groups = [g if len(g) == 4 else (*g, source, threads) for g in groups]
    names = [n for _, cells, _, _ in groups for n in cells]
    if len(set(names)) != len(names):
        raise ValueError(f"{label}: a cell named twice")
    if not recording:
        check_names(expected.keys(), ((n, leg) for n in names for leg in legs), "expected.tsv")
    run_legs = (*legs, "scalac") if recording else legs

    def measure(item):
        group, cells, src, workers = item
        by_leg = {leg: collect(root, leg, group, cells, src, binary, library, workers) for leg in run_legs}
        for leg, results in by_leg.items():
            check_names(results.keys(), cells, f"{group} {leg}")
        return cells, by_leg

    tally = Counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for cells, by_leg in pool.map(measure, groups):
            for n in cells:
                oracle = by_leg["scalac"][n] if recording else expected[n, legs[0]]
                for leg in legs:
                    if not recording and expected[n, leg] != oracle:
                        raise ValueError(f"{n} {leg}: inconsistent scalac record")
                    row = verdict(oracle, by_leg[leg][n])
                    tally[leg, row] += 1
                    yield n, leg, oracle, oracle if row == "as scalac" else by_leg[leg][n], listed_row(row, oracle)
    for leg in legs:
        print(f"{label}: {leg}: " + ", ".join(f"{row} {count}" for (l, row), count in sorted(tally.items()) if l == leg))


def selftest(root, label="program-table"):
    """The oracle's and the harness's failures fail the run; the compiler's own ends and output faults are its cells'
    listed results; refusals by the tree's judge; a pending list holds each by kind (recorded_table's plants)."""
    from recorded_table import differences, load, save
    names = ["a", "b"]
    owners = {("Main.scala", 3): "a"}
    box = {"severity": "error", "file": "Main.scala", "line": 3, "column": 7, "message": ["no"]}
    teq = {"severity": "error", "file": "/x/Main.scala", "line": 3, "col": 7, "message": "no"}

    def fails(what, call):
        try:
            call()
        except ValueError:
            return
        raise ValueError(f"{label} selftest: {what} did not fail the run")

    def gives(what, got, want):
        if got != want:
            raise ValueError(f"{label} selftest: {what}: {got} where {want}")

    # The oracle's and the harness's ends fail the run.
    fails("the oracle's timeout", lambda: build_end("scalac", 124, "", [], owners, names, "plant"))
    fails("the oracle's signal", lambda: build_end("scalac", -9, "", [], owners, names, "plant"))
    fails("a command not found", lambda: build_end("jvm", 127, "", [], owners, names, "plant"))
    fails("timeout(1)'s own failure", lambda: run_end("jvm", 125, "", "", names, False, "plant"))
    fails("scalac's error outside every cell", lambda: build_end("scalac", 1, "", [box | {"line": 9}], owners, names, "plant"))
    fails("a scalac exit with no error", lambda: build_end("scalac", 1, "", [], owners, names, "plant"))
    fails("the oracle's run failing", lambda: run_end("scalac", 1, "a\t1\nb\t2\n", "", names, False, "plant"))
    fails("the oracle's missing line", lambda: run_end("scalac", 0, "a\t1\n", "", names, False, "plant"))
    fails("the oracle's doubled line", lambda: run_end("scalac", 0, "a\t1\na\t1\nb\t2\n", "", names, False, "plant"))
    fails("the oracle's malformed line", lambda: run_end("scalac", 0, "a\t1\nb 2\n", "", names, False, "plant"))
    fails("the oracle's line of no cell", lambda: run_end("scalac", 0, "a\t1\nb\t2\nc\t3\n", "", names, False, "plant"))
    fails("a teq build with no diagnostics record", lambda: errors_of(root, "jvm", ""))
    # The compiler under test's own ends are its cells' results.
    gives("teq's timeout", build_end("jvm", 124, "", [], owners, names, "plant"), {"a": ("timed out", ""), "b": ("timed out", "")})
    gives("teq's signal", build_end("js", -11, "", [], owners, names, "plant")["a"], ("signal", ""))
    gives("teq's panic", build_end("js", 101, "thread 'main' panicked at", [], owners, names, "plant")["a"], ("panic", ""))
    gives("teq's build failing with no diagnostic", build_end("js", 1, "", [], owners, names, "plant")["a"], ("build failed", "exit 1"))
    gives("teq's error outside every cell", set(build_end("jvm", 1, "", [teq | {"line": 9}], owners, names, "plant")), {"a", "b"})
    gives("teq's run failing", run_end("jvm", 1, "", "", names, False, "plant")["b"], ("run failed", "exit 1"))
    gives("teq's run timing out", run_end("js", 124, "", "", names, False, "plant")["b"], ("timed out", "exit 124"))
    gives("teq's missing line", run_end("jvm", 0, "a\t1\n", "", names, False, "plant")["b"], ("no line", ""))
    gives("teq's doubled line", run_end("jvm", 0, "a\t1\nb\t2\nb\t2\n", "", names, False, "plant")["b"], ("printed twice", ""))
    gives("teq's stray output", run_end("jvm", 0, "a\t1\nb\t2\nzz\n", "", names, False, "plant")["a"], ("stray output", ""))
    gives("a whole cell", run_end("jvm", 0, "x\ny\n", "", ["w"], True, "plant"), {"w": ("accepted", '["x", "y"]')})
    gives("two runs' identity hashes", run_end("jvm", 0, "[I@38bc8ab5\n", "", ["w"], True, "plant"),
          run_end("scalac", 0, "[I@612fc6eb\n", "", ["w"], True, "plant"))
    gives("an array's text against its hash", verdict(run_end("scalac", 0, "[I@38bc8ab5\n", "", ["w"], True, "plant")["w"],
                                                      run_end("js", 0, "Array(1, 1)\n", "", ["w"], True, "plant")["w"]), "wrong value")
    # A refusal by the tree's judge.
    scalac = ("refused", json.dumps([box], sort_keys=True))
    gives("a refusal as scalac's", verdict(scalac, ("refused", json.dumps([teq]))), "as scalac")
    gives("a refusal in other words", verdict(scalac, ("refused", json.dumps([teq | {"message": "yes"}]))), "wrong refusal")
    gives("a refusal at another column", verdict(scalac, ("refused", json.dumps([teq | {"col": 8}]))), "wrong refusal")
    gives("a refusal of two errors", verdict(scalac, ("refused", json.dumps([teq, teq]))), "wrong refusal")
    gives("an acceptance where scalac refuses", verdict(scalac, ("accepted", "1")), "accepted where scalac refuses")
    gives("a refusal where scalac accepts", verdict(("accepted", "1"), scalac), "refused where scalac accepts")
    gives("a wrong value", verdict(("accepted", "1"), ("accepted", "2")), "wrong value")
    gives("teq's timeout as its kind", verdict(("accepted", "1"), ("timed out", "")), "timed out")
    # The pending list holds each difference by kind: recorded_table's own plants, over these records.
    a, b = ("a", "jvm"), ("b", "jvm")
    expected = {a: ("accepted", "1"), b: scalac}
    path = root / "plant.tsv"

    def plant(what, rows, problems, pending=None):
        save(path, ("status", "output"), rows)
        got = [p for _, p in differences(expected, pending or {}, load(path, 2))[0]]
        gives(what, got, problems)

    plant("a missing record", {a: expected[a]}, ["missing leg"])
    plant("a record of an unknown cell", expected | {("c", "jvm"): expected[a]}, ["stray leg"])
    plant("an unlisted teq timeout", expected | {b: ("timed out", "")}, ["unlisted difference"])
    plant("a listed teq timeout that now answers", expected, ["now matches scalac"], {b: ("timed out", "timed out", "")})
    plant("a listed teq timeout", expected | {b: ("timed out", "")}, [], {b: ("timed out", "timed out", "")})
    plant("an unlisted wrong value", expected | {a: ("accepted", "2")}, ["unlisted difference"])
    plant("a listed wrong value", expected | {a: ("accepted", "2")}, [], {a: ("wrong value", "accepted", "2")})
    plant("a good record", expected, [])
    save(path, ("status", "output"), expected)
    path.write_text(path.read_text() + path.read_text().splitlines()[-1] + "\n")
    fails("a duplicate record", lambda: load(path, 2))
    path.write_text(path.read_text().splitlines()[0] + "\na\tjvm\taccepted\n")
    fails("a malformed record", lambda: load(path, 2))
    # A listed cell is bound to scalac's record: the row it was listed under is not the row of a changed record.
    listed = listed_row("wrong value", ("accepted", "1"))
    if listed == listed_row("wrong value", ("accepted", "PLANTED")) or listed_row("as scalac", ("accepted", "1")) != "as scalac":
        raise ValueError(f"{label} selftest: a listed cell's row is not bound to scalac's record")
    # Every leg passes a group's worker count: a leg that dropped it would run one worker twice.
    for leg in LEGS:
        if build_args(leg, ["Main.scala"], "teq", "library.jar", 8)[-2:] != ["--threads", "8"]:
            raise ValueError(f"{label} selftest: the {leg} leg drops its worker count")
    print(f"{label} selftest: 12 oracle and harness failures fail the run; 13 of teq's own ends and output faults are"
          f" its cells' results; 8 refusals and values judged; 10 records held to the pending list by kind; a listed"
          f" cell bound to scalac's record; every leg given its worker count")
