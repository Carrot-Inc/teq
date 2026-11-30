"""Generate typed numeric expressions, collect each compiler's verdict and judge the table."""

import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import groupby

from leg_options import proof_options, write_wrapper
from recorded_table import check_names, differences, load, save

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
import dotty  # noqa: E402  (the tree's judge of a refusal; it puts tests/scala3-typing on the path)
from harness import scalac_diagnostics  # noqa: E402


OPERATORS = {
    "arithmetic": (("plus", "+"), ("minus", "-"), ("times", "*"), ("div", "/"), ("mod", "%")),
    "order": (("lt", "<"), ("le", "<="), ("gt", ">"), ("ge", ">=")),
    "equality": (("eq", "=="), ("ne", "!=")),
    "bitwise": (("and", "&"), ("or", "|"), ("xor", "^")),
    "shift": (("shl", "<<"), ("shr", ">>"), ("ushr", ">>>")),
}
# The declared operand types, their java.lang boxes, and left and right values.
OPERANDS = {
    "Int": ("Integer", "1", "2"),
    "Byte": ("Byte", "(-7).toByte", "2.toByte"),
    "Short": ("Short", "3.toShort", "3.toShort"),
    "Char": ("Character", "'A'", "'A'"),
    "Long": ("Long", "-13L", "3L"),
    "Float": ("Float", "3.5f", "2.5f"),
    "Double": ("Double", "-7.5", "3.5"),
}
CONVERSIONS = (("Byte", "Char"), ("Int",), ("Long",), ("Int", "Double"))
LEGS = ("jvm", "js", "check")


@dataclass(frozen=True)
class Cell:
    op: str
    symbol: str
    group: str
    left: str
    form: str
    right: str

    @property
    def name(self):
        right = OPERANDS[self.right][0] if self.form == "box" else self.right
        return "_".join((self.op, self.left, self.form, right))

    @property
    def scope(self):
        return "To" + self.right if self.form == "conv" else "Values"


def cells():
    for group, operators in OPERATORS.items():
        for op, symbol in operators:
            for left in OPERANDS:
                for targets in CONVERSIONS:
                    yield Cell(op, symbol, group, left, "conv", "_".join(targets))
                for right in OPERANDS:
                    yield Cell(op, symbol, group, left, "value", right)
                    yield Cell(op, symbol, group, left, "box", right)


def source(batch):
    lines = ["import scala.language.implicitConversions", "trait TName[T] { def name: String }", "object TName {"]
    for t in (*OPERANDS, "Boolean"):
        lines.append(f'  given TName[{t}] with {{ def name: String = "{t}" }}')
    lines += ["}", "object Result {", "  def show[T](cell: String, value: T)(using t: TName[T]): Unit =",
              '    println(cell + "\\t" + t.name + "\\t" + value)', "}"]
    owners = {}
    for scope, members in groupby(sorted(batch, key=lambda c: c.scope), key=lambda c: c.scope):
        lines.append(f"object {scope} {{")
        if scope != "Values":
            lines.append("  class N")
            for t in scope.removeprefix("To").split("_"):
                lines.append(f"  given Conversion[N, {t}] = _ => {OPERANDS[t][2]}")
        for c in members:
            if c.form == "conv":
                right_type, rhs = "N", "new N"
            else:
                box, _, rhs = OPERANDS[c.right]
                right_type = "java.lang." + box if c.form == "box" else c.right
            lines += [f"  def {c.name}(): Unit = {{", f"    val left: {c.left} = {OPERANDS[c.left][1]}",
                      f"    val right: {right_type} = {rhs}", f"    val result = left {c.symbol} right"]
            owners[len(lines)] = c.name
            lines += [f'    Result.show("{c.name}", result)', "  }"]
        lines.append("}")
    lines += ["object Main {", "  def main(args: Array[String]): Unit = {"]
    lines += [f"    {c.scope}.{c.name}()" for c in batch]
    return "\n".join(lines + ["  }", "}", ""]), owners


def command(args, directory, stage):
    proc = subprocess.run(["timeout", "180", *args], cwd=directory, text=True, capture_output=True)
    for suffix, data in (("out", proc.stdout), ("err", proc.stderr), ("exit", str(proc.returncode))):
        (directory / f"{stage}.{suffix}").write_text(data)
    return proc


def scalac_errors(stderr):
    """scalac's error boxes as tests/board/dotty.py's judge reads them (harness.scalac_diagnostics)."""
    for severity, file, line, col, msg in scalac_diagnostics(stderr):
        if severity == "error":
            yield line, {"severity": severity, "file": file, "line": line, "column": col, "message": list(msg)}


def teq_errors(directory):
    for raw in (directory / "diagnostics.jsonl").read_text().splitlines():
        d = json.loads(raw)
        if d["severity"] == "error":
            yield d["line"], {k: d.get(k) for k in ("severity", "file", "line", "col", "message")}


# The compiler under test's own end on a batch: each of its cells' result, listed by kind (the oracle's or the harness's
# fails the run).
def own_end(code):
    return "panic" if code == 101 else "timed out" if code in (124, 137) else "signal" if code < 0 or code > 128 else None


def refusals(directory, leg, proc, owners):
    if leg != "scalac" and own_end(proc.returncode):
        return {name: (own_end(proc.returncode), "") for name in owners.values()}
    errors = {}
    diagnostics = scalac_errors(proc.stderr) if leg == "scalac" else teq_errors(directory)
    for line, diag in diagnostics:
        # A refused expression can also leave Result.show without an inferred TName.
        if line not in owners and owners.get(line - 1) in errors:
            continue
        if line not in owners:
            raise ValueError(f"{directory}/Main.scala:{line}: error outside operator expression: {diag['message']}")
        errors.setdefault(owners[line], ("refused", []))[1].append(diag)
    if proc.returncode != int(bool(errors)):
        raise ValueError(f"{directory}: build exit {proc.returncode}, {len(errors)} mapped refusals\n{proc.stderr[-2000:]}")
    # A record's fields are strings (recorded_table.py): the cell's diagnostics as JSON.
    return {name: (status, json.dumps(diags, sort_keys=True)) for name, (status, diags) in errors.items()}


def collect(root, leg, batch, binary, library):
    def build(candidates, stage):
        directory = root / leg / batch[0].group / stage
        directory.mkdir(parents=True)
        program, owners = source(candidates)
        (directory / "Main.scala").write_text(program)
        if leg == "scalac":
            (directory / "classes").mkdir()
            args = ["scala-cli", "compile", "-S", "3.8.4", "--server=false", "--jvm", "system",
                    "-color:never", "Main.scala", "-d", "classes"]
        else:
            args = [binary, "compiler", "check" if leg == "check" else "build", "Main.scala",
                    "--diagnostics", "diagnostics.jsonl"]
            if leg == "jvm":
                args += ["--target", "jvm", "--std=scala-library", "--classpath", library, "-o", "batch.jar"]
            elif leg == "js":
                args += ["-o", "batch.js"]
        proc = command(args, directory, "build")
        return directory, refusals(directory, leg, proc, owners)

    directory, results = build(batch, "all")
    accepted = [c for c in batch if c.name not in results]
    if results and accepted:
        directory, more = build(accepted, "accepted")
        if more:
            raise ValueError(f"{directory}: second pass refused {list(more)}")
    if leg == "check":
        results.update({c.name: ("accepted", "") for c in accepted})
    elif accepted:
        if leg == "js":
            args = ["node", "batch.js"]
        else:
            classes, main = ("classes", "Main") if leg == "scalac" else ("batch.jar", "TeqMain")
            args = ["java", "-XX:-UsePerfData", "-Xverify:all", "-cp", classes + os.pathsep + library, main]
        proc = command(args, directory, "run")
        if proc.returncode and leg != "scalac":
            results.update({c.name: (own_end(proc.returncode) or "run failed", f"exit {proc.returncode}") for c in accepted})
            return results
        if proc.returncode:
            raise ValueError(f"{directory}: run exit {proc.returncode}\n{proc.stderr[:1500]}")
        rows = [line.split("\t") for line in proc.stdout.splitlines()]
        check_names((r[0] for r in rows), (c.name for c in accepted), directory)
        for name, typename, value in rows:
            results[name] = ("accepted", typename + "\t" + value)
    return results


def observations(root, recording):
    legs = (*LEGS, "scalac") if recording else LEGS
    binary, library = os.environ["NUMERIC_TEQ"], os.environ["NUMERIC_LIBRARY"]

    def measure_group(batch):
        by_leg = {}
        for leg in legs:
            by_leg[leg] = collect(root, leg, batch, binary, library)
            check_names(by_leg[leg].keys(), (c.name for c in batch), f"{batch[0].group} {leg}")
        return batch, by_leg

    batches = [list(group) for _, group in groupby(cells(), key=lambda c: c.group)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        yield from pool.map(measure_group, batches)


def bound(actual, oracle):
    """A departure's record bound to the scalac record it is listed against (the fail-closed rule's ninth plant): a
    changed oracle record makes the listed departure a changed one."""
    return actual[0], actual[1] + "\t[scalac " + hashlib.sha1(json.dumps(oracle).encode()).hexdigest()[:12] + "]"


def verdict(oracle, actual):
    if oracle[0] != actual[0]:
        if actual[0] in ("accepted", "refused"):
            return "accepted where scalac refuses" if actual[0] == "accepted" else "refused where scalac accepts"
        return actual[0]  # the compiler's own end: timed out, signal, run failed
    if actual[0] == "refused":
        # The tree's judge, called: severity, file, line, column and the message's lines (dotty.py `comparable`).
        judged, _ = dotty.held_to_oracle("\0", {"diagnostics": json.loads(oracle[1])}, json.loads(actual[1]))
        return {"pass": "as scalac", "marks": "undecided"}.get(judged, "wrong refusal")
    return "as scalac" if oracle == actual else "wrong value or static type"


def check_option(option, targets, name, expected, base, wrapped):
    for leg in LEGS:
        real, result = base.get(leg, {}), wrapped.get(leg, {})
        if leg in targets:
            proved = (name in real and real[name][0] != "panic" and name in result
                      and verdict(expected[name, leg], result[name]) == "panic")
        else:
            proved = name in result and result == real
        if not proved:
            raise ValueError(f"a leg's option not proved: {option}, {leg}")


def prove_options(root, recording, expected):
    sample = next(cells())
    binary, library = os.environ["NUMERIC_TEQ"], os.environ["NUMERIC_LIBRARY"]
    base = {leg: collect(root / "base", leg, [sample], binary, library) for leg in LEGS}
    if recording:
        oracle = collect(root / "oracle", "scalac", [sample], binary, library)[sample.name]
        expected = {(sample.name, leg): ("accepted", "") if leg == "check" and oracle[0] == "accepted" else oracle
                    for leg in LEGS}
    for option, (targets, condition) in proof_options(LEGS).items():
        wrapper = write_wrapper(root / option, binary, option, condition)
        wrapped = {}
        for leg in LEGS:
            try:
                wrapped[leg] = collect(wrapper.parent, leg, [sample], wrapper, library)
            except (OSError, ValueError) as error:
                raise ValueError(f"a leg's option not proved: {option}, {leg}: {error}") from error
        check_option(option, targets, sample.name, expected, base, wrapped)
        print(f"numeric-operators proof: {option}: {', '.join(sorted(targets))} panic, other legs equal")


def recorded(root, recording, expected, skipped):
    counts = defaultdict(Counter)
    totals = Counter()
    wrong = {}
    if not recording:
        check_names(expected.keys(), ((c.name, leg) for c in cells() for leg in LEGS), "expected.tsv")
    prove_options(root / "proof", recording, expected)
    for batch, by_leg in observations(root, recording):
        for c in batch:
            oracle = by_leg["scalac"][c.name] if recording else expected[c.name, "jvm"]
            totals[oracle[0]] += 1
            for leg in LEGS:
                want = ("accepted", "") if leg == "check" and oracle[0] == "accepted" else oracle
                if not recording and expected[c.name, leg] != want:
                    raise ValueError(f"{c.name} {leg}: inconsistent scalac record")
                actual = by_leg[leg][c.name]
                row = verdict(want, actual)
                counts[c.form, c.group, leg][row] += 1
                if row != "as scalac":
                    wrong.setdefault(c.name, {})[leg] = row
                reason = row
                if (leg == "js" and row == "wrong value or static type" and by_leg["jvm"][c.name] == oracle
                        and actual[1].split("\t", 1)[0] == oracle[1].split("\t", 1)[0]):
                    reason = "js prints the number as JavaScript does (the jvm leg is scalac's)"
                # The shared table judge compares entire records, including the oracle's diagnostic code.
                yield c.name, leg, want, want if row == "as scalac" else bound(actual, want), reason
    print(f"numeric-operators: {sum(totals.values())} cells, scalac accepted {totals['accepted']}, refused {totals['refused']}")
    columns = ("as scalac", "refused where scalac accepts", "accepted where scalac refuses",
               "wrong value or static type", "wrong refusal", "undecided", "timed out", "signal", "run failed")
    print("form", "operators", "leg", *columns, sep="\t")
    for key, tally in counts.items():
        print(*key, *(tally[k] for k in columns), sep="\t")
    for name, rows in list(wrong.items())[:10]:
        print(name, ", ".join(f"{leg} {v}" for leg, v in rows.items()), sep="\t")


class Ended:
    """A finished process for the self-test: its exit and its streams."""
    def __init__(self, returncode, stderr=""):
        self.returncode, self.stderr = returncode, stderr


def selftest(root):
    diag = {"severity": "error", "file": "Main.scala", "line": 3, "column": 7, "message": ["ambiguous"]}
    a, b = ("a", "jvm"), ("b", "check")
    expected = {a: ("accepted", "Int\t3"), b: ("refused", json.dumps([diag], sort_keys=True))}
    pending = {b: ("accepted where scalac refuses", "accepted", "")}
    path = root / "records.tsv"

    def plant(label, rows, reason, known=None):
        save(path, ("status", "output"), rows)
        errors, _ = differences(expected, known or {}, load(path, 2))
        if [problem for _, problem in errors] != [reason]:
            raise ValueError(f"selftest missed {label}: {errors}")
        print(f"numeric-operators selftest: {label} rejected ({reason})")

    def fails(label, run):
        try:
            run()
        except ValueError:
            print(f"numeric-operators selftest: {label} fails the run")
            return
        raise ValueError(f"selftest missed {label}")

    base = dict.fromkeys(LEGS, {"a": expected[a]})
    wrapped = base | {"jvm": {"a": ("panic", "")}}
    def option(results):
        oracle = {("a", leg): expected[a] for leg in LEGS}
        check_option("--std=scala-library", {"jvm"}, "a", oracle, base, results)
    option(wrapped)
    fails("dropped option", lambda: option(base))
    fails("leaked option", lambda: option(wrapped | {"js": wrapped["jvm"]}))
    fails("missing proof result", lambda: option({leg: wrapped[leg] for leg in ("jvm", "js")}))

    plant("missing record", {a: expected[a]}, "missing leg")
    save(path, ("status", "output"), expected)
    with path.open("a") as out:
        print(path.read_text().splitlines()[-1], file=out)
    fails("duplicate record", lambda: load(path, 2))
    path.write_text(path.read_text().splitlines()[0] + "\nb\tcheck\trefused\n")
    fails("malformed record", lambda: load(path, 2))
    plant("unknown cell", expected | {("stray", "jvm"): expected[a]}, "stray leg")
    owners = {3: "b"}
    fails("the oracle's timeout", lambda: refusals(root, "scalac", Ended(124), owners))
    fails("the harness's failure (the oracle's command not found)", lambda: refusals(root, "scalac", Ended(127), owners))
    if refusals(root, "jvm", Ended(124), owners) != {"b": ("timed out", "")}:
        raise ValueError("selftest: the compiler's own timeout is not its cells' listed result")
    timed = {b: ("timed out", "")}
    plant("an unlisted compiler timeout", expected | timed, "unlisted difference")
    plant("a listed compiler timeout that now answers", expected, "now matches scalac", {b: ("timed out", "timed out", "")})
    for label, key, value in (("wrong value", a, "Int\t4"), ("wrong static type", a, "Long\t3")):
        plant(label, expected | {key: (expected[key][0], value)}, "unlisted difference")
    teq = {"severity": "error", "file": "Main.scala", "line": 3, "col": 7, "message": "ambiguous"}
    for label, other, want in (("wrong refusal text", teq | {"message": "other"}, "wrong refusal"),
                               ("wrong caret", teq | {"col": 8}, "wrong refusal"),
                               ("teq's record equal to scalac's (no code compared)", teq, "as scalac")):
        if verdict(expected[b], ("refused", json.dumps([other]))) != want:
            raise ValueError(f"selftest: {label} not judged {want}")
        print(f"numeric-operators selftest: {label}: {want}")
    plant("head regression", {a: ("refused", json.dumps([diag])), b: pending[b][1:]}, "unlisted difference", pending)
    # The review's 5b: a pending cell whose scalac record changed while teq's departure stayed is a changed difference.
    listed = {b: ("wrong refusal",) + bound(("refused", "x"), expected[b])}
    moved = {b: ("refused", json.dumps([diag | {"message": ["PLANTED DIFFERENT SCALAC ERROR"]}], sort_keys=True))}
    errors, _ = differences(expected | moved, listed, {a: expected[a], b: bound(("refused", "x"), moved[b])})
    if [p for _, p in errors] != ["changed difference"]:
        raise ValueError(f"selftest: a pending cell's changed scalac record read green: {errors}")
    print("numeric-operators selftest: a pending cell's changed scalac record rejected (changed difference)")
    if own_end(101) != "panic":
        raise ValueError("selftest: the compiler's panic is not its cells' listed kind")
