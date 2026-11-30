#!/usr/bin/env python3
"""Generate and judge the java.lang.Enum cases against Scala 3.8.4.

Run --sample BUILD [names...] for each of scalac, Scala.js, jvm, interp, js and
js-scala-library in the same --out directory. --generate writes the gate cases
and manifest from the scalac records. --judge checks both and writes table.tsv
and departures.tsv. Scala.js is reported beside the four teq targets.
A refusal cell is judged by tests/board/dotty.py's judge (`held_to_oracle`).
--keep-oracle stores scalac's and Scala.js's records (java_enum_oracle.json).
THE GATE's LINE, --check (tests/support/java-enum-table.sh): the four teq builds
sampled afresh beside those records, judged, and java_enum_table.tsv and
java_enum_departures.tsv held to the tree's; --update rewrites the two.
"""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from case_jars import jars_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
import dotty  # noqa: E402  (the tree's judge of a refusal; it puts tests/scala3-typing on the path)
from harness import scalac_diagnostics  # noqa: E402


@dataclass(frozen=True)
class Record:
    built: bool
    exit: int
    lines: tuple[str, ...] = ()
    diagnostic: str = ""
    # A teq build's `--diagnostics` records; None where none were taken.
    diagnostics: list | None = None


def judge(expected, record, excluded=False):
    """Compare a single program, preserving partial output and process status."""
    counts = Counter()
    faults = []
    if excluded:
        if record.built:
            faults.append("exclusion built")
        counts["excluded"] = len(expected)
    elif not record.built:
        faults.append("unexpected build failure")
        counts["missing"] = len(expected)
    else:
        if record.exit:
            faults.append(f"run exited {record.exit}")
        # Each line is a known cell's, once, with its tab: three rules, each its own fault. With them and the missing
        # count, a changed number of lines cannot pass, so no rule counts the lines.
        observed = {}
        for line in record.lines:
            key, sep, value = line.partition("\t")
            if not sep:
                faults.append(f"malformed line {line!r}")
            elif key not in expected:
                faults.append(f"unknown cell {line!r}")
            elif key in observed:
                faults.append(f"duplicate line {line!r}")
            observed.setdefault(key, value)
        for key, value in expected.items():
            if key not in observed:
                counts["missing"] += 1
            elif observed[key] != value:
                counts["WRONG"] += 1
            else:
                counts["right"] += 1
    return counts, faults


def passed(verdict):
    counts, faults = verdict
    return not (faults or counts["WRONG"] or counts["missing"])


BOX = ("-- [E164] Declaration Error: /plant/Main.scala:4:15 \n4 |  def name(): String = \"x\"\n"
       "  |               ^\n  |error overriding method name\n  |  cannot override final member\n1 error found\n")


def self_test():
    # One cell's value is empty, so that a line without its tab reads as that cell's right value.
    expected = {"E.A name": "A", "E.B name": "B", "E.E name": ""}
    good = Record(True, 0, ("E.A name\tA", "E.B name\tB", "E.E name\t"))
    refused = Record(False, 1, diagnostic="platform definition")
    assert passed(judge(expected, good))
    assert passed(judge(expected, refused, excluded=True))
    # Each plant's verdict is its own rule's alone: its fault, or its count.
    whole = Counter(right=3)
    plants = [
        ("wrong cell", replace(good, lines=("E.A name\tx", *good.lines[1:])), False, Counter(right=2, WRONG=1), []),
        ("missing line", replace(good, lines=good.lines[1:]), False, Counter(right=2, missing=1), []),
        ("unexpected build failure", refused, False, Counter(missing=3), ["unexpected build failure"]),
        ("runtime throw after printing", replace(good, exit=1), False, whole, ["run exited 1"]),
        ("exclusion built", good, True, Counter(excluded=3), ["exclusion built"]),
        # The three line rules, the count whole and every cell right.
        ("unknown cell", replace(good, lines=good.lines + ("E.Z name\tA",)), False, whole, ["unknown cell"]),
        ("duplicate record", replace(good, lines=good.lines + good.lines[:1]), False, whole, ["duplicate line"]),
        ("malformed line", replace(good, lines=good.lines[:2] + ("E.E name",)), False, whole, ["malformed line"]),
    ]
    accepted = []
    for name, record, excluded, counts, faults in plants:
        got, said = judge(expected, record, excluded)
        if passed((got, said)) or got != counts or [f.split(" '")[0] for f in said] != faults:
            accepted.append(name)
    # A refusal: right only where the build refused with scalac's diagnostics by the tree's judge.
    entry = scalac_entry(Record(False, 1, diagnostic=BOX))
    same = {"severity": "error", "file": "/plant/Main.scala", "line": 4, "col": 16,
            "message": "error overriding method name\ncannot override final member"}
    refusals = (
        ("refusal as scalac's", Record(False, 1, diagnostics=[same]), True),
        ("refusal at another column", Record(False, 1, diagnostics=[{**same, "col": 15}]), False),
        ("refusal in other words", Record(False, 1, diagnostics=[{**same, "message": "error overriding"}]), False),
        ("a second error", Record(False, 1, diagnostics=[same, same]), False),
        ("no error recorded", Record(False, 1, diagnostics=[]), False),
        ("accepted", Record(True, 1, diagnostics=[same]), False),
        ("a panic after scalac's diagnostic", Record(False, 101, diagnostics=[same]), False))
    for name, record, right in refusals:
        if refusal(entry, record, "jvm", Path("/plant"))[0] != right:
            accepted.append(name)
    if accepted:
        raise AssertionError(accepted)
    # Records the suite cannot judge fail the run: a refusal with no diagnostics record, a scalac refusal read as none,
    # and scalac's refusal read as fewer errors than its manifest's.
    for label, call in (("no diagnostics record", lambda: refusal(entry, Record(False, 1), "jvm", Path("/plant"))),
                        ("scalac's refusal unread", lambda: refusal({"diagnostics": []}, Record(False, 1, diagnostics=[]), "jvm", Path("/plant"))),
                        ("a box of scalac's dropped", lambda: scalac_entry(Record(False, 1, diagnostic=BOX), [{}, {}]))):
        try:
            call()
        except ValueError:
            continue
        raise AssertionError(label)
    # A record the suite cannot read fails the run: missing, or not JSON.
    import tempfile
    probe = Program("java_enum_plant", "object Main\n", [])
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp) / probe.name / "jvm"
        d.mkdir(parents=True)
        (d / "Main.scala").write_text(probe.source)
        for label, content in (("missing record", None), ("malformed record", "{not json")):
            if content is not None:
                (d / "record.json").write_text(content)
            try:
                read_record(Path(tmp), probe, "jvm")
            except (OSError, ValueError, TypeError):
                continue
            raise AssertionError(label)
    # A harness process cut at its bound or killed fails the run.
    for label, code in (("timed out", 124), ("killed", -9)):
        try:
            checked_status(code, "plant", label)
        except RuntimeError:
            continue
        raise AssertionError(label)
    print(f"java_enum_table self-test: {len(plants)} planted cells each rejected by its own rule alone, {len(refusals)} "
          "refusals judged as planted by the tree's judge, 7 unreadable records and harness failures rejected")


ROOT = Path(__file__).resolve().parents[2]
SUPPORT = ROOT / "tests/support"
MANIFEST = SUPPORT / "java_enum_manifest.json"
ORACLE = SUPPORT / "java_enum_oracle.json"
TSVS = {"table.tsv": SUPPORT / "java_enum_table.tsv", "departures.tsv": SUPPORT / "java_enum_departures.tsv"}
ORACLE_BUILDS = ("scalac", "Scala.js")
BUILDS = ("scalac", "Scala.js", "jvm", "interp", "js", "js-scala-library")
STATUS_DEP = "org.scala-sbt:test-interface:1.0"
SCALAJS = "1.22.0"
OWN = "enum P extends java.lang.Enum[P]:\n  case A, B, C\n"


@dataclass(frozen=True)
class Enum:
    name: str
    typ: str
    constants: str
    decl: str = ""
    needs_status: bool = False


# The public constants in declaration order (JDK 24 and test-interface 1.0).
ENUMS = [
    Enum("month", "java.time.Month", "JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER"),
    Enum("day_of_week", "java.time.DayOfWeek", "MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY"),
    Enum("chrono_unit", "java.time.temporal.ChronoUnit", "NANOS MICROS MILLIS SECONDS MINUTES HOURS HALF_DAYS DAYS WEEKS MONTHS YEARS DECADES CENTURIES MILLENNIA ERAS FOREVER"),
    Enum("time_unit", "java.util.concurrent.TimeUnit", "NANOSECONDS MICROSECONDS MILLISECONDS SECONDS MINUTES HOURS DAYS"),
    Enum("characteristics", "java.util.stream.Collector.Characteristics", "CONCURRENT UNORDERED IDENTITY_FINISH"),
    Enum("thread_state", "java.lang.Thread.State", "NEW RUNNABLE BLOCKED WAITING TIMED_WAITING TERMINATED"),
    Enum("rounding_mode", "java.math.RoundingMode", "UP DOWN CEILING FLOOR HALF_UP HALF_DOWN HALF_EVEN UNNECESSARY"),
    Enum("status", "sbt.testing.Status", "Success Error Failure Skipped Ignored Canceled Pending", needs_status=True),
    Enum("standard_open_option", "java.nio.file.StandardOpenOption", "READ WRITE APPEND TRUNCATE_EXISTING CREATE CREATE_NEW DELETE_ON_CLOSE SPARSE SYNC DSYNC"),
    Enum("standard_copy_option", "java.nio.file.StandardCopyOption", "REPLACE_EXISTING COPY_ATTRIBUTES ATOMIC_MOVE"),
    Enum("link_option", "java.nio.file.LinkOption", "NOFOLLOW_LINKS"),
    Enum("file_visit_option", "java.nio.file.FileVisitOption", "FOLLOW_LINKS"),
    Enum("file_visit_result", "java.nio.file.FileVisitResult", "CONTINUE TERMINATE SKIP_SUBTREE SKIP_SIBLINGS"),
    Enum("posix_file_permission", "java.nio.file.attribute.PosixFilePermission", "OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_WRITE GROUP_EXECUTE OTHERS_READ OTHERS_WRITE OTHERS_EXECUTE"),
    Enum("redirect_type", "java.lang.ProcessBuilder.Redirect.Type", "PIPE INHERIT READ WRITE APPEND"),
    Enum("own", "P", "A B C", decl=OWN),
]


@dataclass
class Program:
    name: str
    source: str
    keys: list[str]
    needs_status: bool = False


def program(name, fact, body, keys, decl="", members="", needs_status=False):
    header = f"// {fact}\n"
    if needs_status:
        header += f"// jvm-dep: {STATUS_DEP}\n"
    source = f"{header}{decl}object Main:\n{members}  def main(args: Array[String]): Unit =\n"
    source += "".join("    " + line + "\n" for line in body.splitlines())
    return Program("java_enum_" + name, source, keys, needs_status)


def reads(enum, section):
    name, typ, decl = enum.name, enum.typ, enum.decl
    constants = enum.constants.split()
    first = f"{typ}.{constants[0]}"
    members = ""
    params = f"label: String, v: {typ}"
    calls = [f'check("{c}", {typ}.{c})' for c in constants]
    body, keys = [], []
    if section == "direct":
        # Scala's generated values is parameterless. Java's values() is a method.
        values = f"{typ}.values" if decl else f"{typ}.values()"
        body = [f'println("values\\t" + {values}.map(_.name()).mkString(","))']
        expressions = [
            ("name", "v.name()"), ("ordinal", "v.ordinal()"), ("toString", "v.toString"),
            ("equals self", "v.equals(v)"), ("equals first", f"v.equals({first})"),
            ("== first", f"v == {first}"), ("hashCode==identity", "v.hashCode() == System.identityHashCode(v)"),
            ("##==hashCode", "v.## == v.hashCode()"), ("valueOf eq", f"{typ}.valueOf(label) eq v"),
            ("match first", f'v match {{ case {first} => "first"; case _ => "other" }}'),
            ("Any toString", "(v: Any).toString"), ("Any ==", "(v: Any) == (v: Any)"),
            ("Any hashCode==identity", "(v: Any).hashCode == System.identityHashCode(v)"),
        ]
        fact = f"{typ} constants read directly and through Any, including their identity hash."
        keys = ["values"]
    elif section == "compare":
        expressions = [("compareTo first", f"v.compareTo({first})")]
        fact = f"{typ}.compareTo returns the difference of ordinals."
    elif section == "typed":
        body, keys = [f"val x: java.lang.Enum[?] = {first}"], []
        members = ('  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =\n'
                   '    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))\n')
        expressions = [
            ("Enum name", "e.name()"), ("Enum ordinal", "e.ordinal()"), ("Enum toString", "e.toString"),
            ("Enum hashCode==identity", "e.hashCode() == System.identityHashCode(v)"),
            ("Enum equals self", "e.equals(v)"), ("Comparable compareTo first", f"(v: Comparable[{typ}]).compareTo({first})"),
            ("generic", f"generic(v, {first})"),
        ]
        params = f"label: String, v: {typ}, e: java.lang.Enum[?]"
        calls = [f'check("{constants[0]}", {first}, x)']
        calls += [f'check("{c}", {typ}.{c}, {typ}.{c})' for c in constants[1:]]
        fact = f"{typ} has the same state through Enum, Comparable and an F-bound."
    elif section == "declaring":
        return program(name + "_declaring", f"A {typ} constant reports its declaring enum.",
                       f'println("declaring class\\t" + ({first}.getDeclaringClass == classOf[{typ}]))',
                       ["declaring class"], decl, needs_status=enum.needs_status)
    else:
        raise ValueError(section)
    members += f"  def check({params}): Unit =\n"
    for label, expr in expressions:
        members += f'    println(label + " {label}\\t" + ({expr}))\n'
    keys += [f"{c} {label}" for c in constants for label, _ in expressions]
    return program(name + "_" + section, fact, "\n".join(body + calls), keys, decl, members, enum.needs_status)


def programs():
    for enum in ENUMS:
        for section in ("direct", "compare", "typed", "declaring"):
            yield reads(enum, section)
        if not enum.decl:
            constant = f"{enum.typ}.{enum.constants.split()[0]}"
            yield program(enum.name + "_as_enum", f"A {enum.typ} constant may be assigned to Enum[?].",
                          f'val x: java.lang.Enum[?] = {constant}\n'
                          f'println("Enum parent\\t" + (x eq {constant}))',
                          ["Enum parent"], needs_status=enum.needs_status)
    yield program("serializable", "java.lang.Enum implements java.io.Serializable.",
                  'val e: java.lang.Enum[?] = java.util.concurrent.TimeUnit.DAYS\n'
                  'val s: java.io.Serializable = e\nprintln("Serializable parent\\t" + (s == e))',
                  ["Serializable parent"])
    finals = [
        ("name", 'def name(): String = "x"', "Q.A.name()"),
        ("ordinal", "def ordinal(): Int = 9", "Q.A.ordinal()"),
        ("compareTo", "def compareTo(that: Q): Int = 2", "Q.A.compareTo(Q.A)"),
        ("equals", "def equals(that: Any): Boolean = false", "Q.A.equals(Q.A)"),
        ("hashCode", "def hashCode(): Int = 1", "Q.A.hashCode()"),
        ("clone", "def clone(): AnyRef = this", "Q.A.clone() eq Q.A"),
        ("finalize", "protected def finalize(): Unit = ()", "Q.A.name()"),
        ("getDeclaringClass", "def getDeclaringClass(): Class[Q] = classOf[Q]", "Q.A.getDeclaringClass() == classOf[Q]"),
    ]
    for member, method, expr in finals:
        for modifier, suffix in (("override ", "override"), ("", "bare")):
            decl = f"enum Q extends java.lang.Enum[Q]:\n  case A\n  {modifier}{method}\n"
            yield program(f"final_{member}_{suffix}", f"Enum.{member} is final, including for a Java-style enum.",
                          f'println("ran\\t" + ({expr}))', ["ran"], decl)
    parent_rule = "RefChecks checks the parents of classes and exempts traits."
    for name, decl, expr, fact in [
        ("class_args", 'class X extends java.lang.Enum[X]("a", 0)', 'classOf[X].getName', parent_rule),
        ("class", 'class X extends java.lang.Enum[X]', 'classOf[X].getName', parent_rule),
        ("object", OWN + 'object X extends java.lang.Enum[P]("a", 0)', 'X.name()', parent_rule),
        ("trait", 'trait X extends java.lang.Enum[X]', 'classOf[X].getName', parent_rule),
        ("anonymous", OWN, 'new java.lang.Enum[P]("a", 0) {}.name()', parent_rule),
        ("external", OWN + 'class X extends P', 'classOf[X].getName',
         "An enum case may extend its enum. An external class may not."),
    ]:
        yield program("extends_" + name, fact,
                      f'println("ran\\t" + ({expr}))', ["ran"], decl + "\n")
    time = "java.util.concurrent.TimeUnit.DAYS"
    clone_decl = "enum Q extends java.lang.Enum[Q]:\n  case A\n  def copyConstant(): AnyRef = super.clone()\n"
    for name, method, expr, exception, decl in [
        ("cross_class", "compareTo", f"{time}.asInstanceOf[Comparable[Any]].compareTo(java.time.Month.JANUARY)", "ClassCastException", ""),
        ("null", "compareTo", f"{time}.compareTo(null)", "NullPointerException", ""),
        ("clone", "clone", "Q.A.copyConstant()", "CloneNotSupportedException", clone_decl),
    ]:
        yield program(name, f"Enum.{method} throws {exception} for this operand.",
                      f'try println("result\\t" + ({expr}))\ncatch case _: {exception} => println("result\\t{exception}")',
                      ["result"], decl)
    yield program("case_classes", "Enum.compareTo accepts distinct classes with the same declaring enum.",
                  'println("same runtime class\\t" + (C.A.getClass == C.B.getClass))\n'
                  'println("compareTo\\t" + C.A.compareTo(C.B))',
                  ["same runtime class", "compareTo"],
                  "enum C extends java.lang.Enum[C]:\n  case A extends C\n  case B extends C\n")
    yield program("declaring_body", "A constant with a case-specific method still reports its declaring enum.",
                  'println("case body\\t" + C.B.toString)\n'
                  'println("declaring class\\t" + (C.B.getDeclaringClass == classOf[C]))',
                  ["case body", "declaring class"],
                  'trait Body:\n  override def toString: String = "body"\n'
                  "enum C extends java.lang.Enum[C]:\n  case A extends C\n  case B extends C, Body\n")


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def checked_status(returncode, directory, phase):
    """A harness process cut at its bound (124) or killed by a signal fails the run."""
    if returncode == 124 or returncode < 0:
        raise RuntimeError(f"{directory}: {phase} exited {returncode}")


def capture(command, directory, phase):
    run = subprocess.run(["timeout", "120", *map(str, command)], capture_output=True, text=True)
    (directory / (phase + ".log")).write_text(run.stdout + run.stderr)
    checked_status(run.returncode, directory, phase)
    return run


def recorded(path):
    """A teq build's `--diagnostics` records; the file is written by every build, so its absence fails the run."""
    return [json.loads(line) for line in path.read_text().splitlines()]


def sample(p, build, directory, teq, maven):
    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "Main.scala"
    source.write_text(p.source)
    diag = directory / "diagnostics.jsonl"
    diag.unlink(missing_ok=True)
    if build in ("scalac", "Scala.js"):
        if build == "scalac" and p.needs_status:
            source.write_text(f"//> using dep {STATUS_DEP}\n" + p.source)
        args = ["scala-cli", "run", "-S", "3.8.4", "--server=false", "--jvm", "system", "--color", "never"]
        if build == "Scala.js":
            args += ["--js", "--js-version", SCALAJS]
            if p.needs_status:
                args += ["--dependency", f"org.scala-js:scalajs-test-interface_2.13:{SCALAJS}"]
        compiled = capture([*args, "--command", "--scratch-dir", directory, source], directory, "scala")
        if compiled.returncode:
            return Record(False, compiled.returncode, diagnostic=ANSI.sub("", compiled.stderr))
        run = capture(compiled.stdout.splitlines(), directory, "run")
        return Record(True, run.returncode, tuple(run.stdout.splitlines()), run.stderr)
    if build == "interp":
        run = capture([teq, "interp", source, "--diagnostics", diag], directory, "interp")
        # interp uses exit 1 for both a located compiler error and an uncaught exception.
        refused = run.returncode == 1 and re.search(r"^.*:\d+:\d+: error: ", run.stderr, re.M)
        return Record(not refused, run.returncode, tuple(run.stdout.splitlines()), run.stderr, recorded(diag))
    args = [teq, "compiler", "build", source]
    if build == "jvm":
        product = directory / "probe.jar"
        library = maven / "org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar"
        if not library.is_file():
            raise FileNotFoundError(library)
        _, extra, missing = jars_of(source, "jvm", maven)
        if missing:
            raise FileNotFoundError(missing)
        cp = str(library) + (os.pathsep + extra if extra else "")
        args += ["--target", "jvm", "--classpath", cp]
        execute = ["java", "-cp", str(product) + os.pathsep + cp, "TeqMain"]
    else:
        product = directory / "probe.js"
        args += ["--target", "js"]
        if build == "js-scala-library":
            args += ["--std=scala-library"]
        execute = ["node", product]
    compiled = capture([*args, "-o", product, "--diagnostics", diag], directory, "build")
    if compiled.returncode:
        return Record(False, compiled.returncode, diagnostic=compiled.stderr + compiled.stdout, diagnostics=recorded(diag))
    run = capture(execute, directory, "run")
    return Record(True, run.returncode, tuple(run.stdout.splitlines()), run.stderr)


def scala_errors(diagnostic):
    errors = []
    for block in re.split(r"(?=^-- )", diagnostic, flags=re.M):
        header = re.match(r"^-- (?:\[(E\d+)\] )?[^:\n]*Error:", block)
        if header:
            message = [m.group(1).strip() for m in re.finditer(r"^\s*\|([^\n]+)$", block, re.M)
                       if m.group(1).strip() and set(m.group(1).strip()) != {"^"}]
            if not message:
                raise ValueError("empty scalac diagnostic: " + block)
            errors.append({"code": header.group(1), "message": message})
    return errors


def oracle(p, record):
    if record.built and record.exit == 0:
        values = {}
        for line in record.lines:
            key, tab, value = line.partition("\t")
            if not tab or key in values:
                raise ValueError(f"{p.name}: duplicate or unlabelled oracle line {line!r}")
            values[key] = value
        if list(values) != p.keys:
            raise ValueError(f"{p.name}: scalac printed different cell keys")
        return {"accept": True, "output": values}
    errors = scala_errors(record.diagnostic)
    summary = re.search(r"^(\d+) errors? found$", record.diagnostic, re.M)
    if (record.built or record.exit != 1 or not errors or not summary
            or int(summary[1]) != len(errors) or "Compilation failed" not in record.diagnostic):
        raise ValueError(f"{p.name}: scalac gave no verdict ({record.exit}): {record.diagnostic}")
    return {"accept": False, "errors": errors}


def scalac_entry(record, errors=None):
    """scalac's refusal as the tree's judge reads it: harness.scalac_diagnostics' boxes, each its severity, file,
    line, column and message lines. Given the manifest's `errors`, the boxes' errors must be as many, so that a box
    the reader dropped fails the run rather than passing by absence."""
    entry = {"diagnostics": [{"severity": s, "file": f, "line": l, "column": c, "message": list(m)}
                             for s, f, l, c, m in scalac_diagnostics(record.diagnostic)]}
    if errors is not None and sum(d["severity"] == "error" for d in entry["diagnostics"]) != len(errors):
        raise ValueError(f"scalac's refusal read as other than its manifest's {len(errors)} errors")
    return entry


def refusal(entry, record, build, directory):
    """A refusal cell: (right, the judge's line). Right where the build refused and its diagnostics are scalac's by
    tests/board/dotty.py's judge (`held_to_oracle`: severity, place and message lines, by `comparable`). Scala.js's
    boxes are read as scalac's are. A scalac refusal read as no error, or a teq refusal with no diagnostics record,
    fails the run."""
    if not any(d["severity"] == "error" for d in entry["diagnostics"]):
        raise ValueError(f"{directory}: scalac's refusal read as no error")
    if record.built:
        return False, "accepted where scalac refuses"
    if record.exit != 1:
        return False, f"refused with exit {record.exit}, not a located refusal's 1"
    if build in ("scalac", "Scala.js"):
        diags = [{**d, "col": d["column"], "message": "\n".join(d["message"])} for d in scalac_entry(record)["diagnostics"]]
    elif record.diagnostics is None:
        raise ValueError(f"{directory}: a refusal with no diagnostics record")
    else:
        diags = record.diagnostics
    judged, line = dotty.held_to_oracle(str(directory), entry, diags)
    return judged == "pass", line


def gate_files(p, exp, excluded=False):
    if exp["accept"]:
        dest = ROOT / "tests/cases" / p.name
        source = p.source
        if excluded:
            source = "// The scala-library JavaScript platform lacks this java.time implementation.\n" + source
        return {dest.with_suffix(".scala"): source,
                dest.with_suffix(".expected"): "".join(f"{k}\t{v}\n" for k, v in exp["output"].items())}
    headers = ""
    for error in exp["errors"]:
        headers += f"// scalac {error['code'] or 'error'}\n"
        headers += "".join(f"// expect: {line}\n" for line in error["message"])
    first, rest = p.source.split("\n", 1)
    return {ROOT / "tests/errors" / (p.name + ".scala"): first + "\n" + headers + rest}


def read_record(out, p, build):
    directory = out / p.name / build
    source = directory / "Main.scala"
    prefix = f"//> using dep {STATUS_DEP}\n" if build == "scalac" and p.needs_status else ""
    if source.read_text() != prefix + p.source:
        raise ValueError(f"{source}: results for a different source")
    return Record(**json.loads((directory / "record.json").read_text()))


def regenerate(progs, out):
    data = json.loads(MANIFEST.read_text())
    data["programs"] = {p.name: oracle(p, read_record(out, p, "scalac")) for p in progs}
    for enum in ENUMS:
        reads = data["programs"]["java_enum_" + enum.name + "_direct"]
        if reads["accept"] and reads["output"]["values"].split(",") != enum.constants.split():
            raise ValueError(f"{enum.name}: constant inventory differs from values() on scalac")
    check_exclusions(data)
    for p in progs:
        for path, content in gate_files(p, data["programs"][p.name], p.name in data["exclusions"]["programs"]).items():
            path.parent.mkdir(exist_ok=True)
            path.write_text(content)
        if data["programs"][p.name]["accept"]:
            link_analysis(p)
    MANIFEST.write_text(json.dumps(data, indent=2) + "\n")


def link_analysis(p):
    directory = ROOT / "tests/analysis/cases" / p.name
    directory.mkdir(exist_ok=True)
    link = directory / "Main.scala"
    target = Path("../../../cases") / (p.name + ".scala")
    if not link.is_symlink():
        link.symlink_to(target)
    elif link.readlink() != target:
        raise ValueError(f"{link}: unexpected analysis source")


def check_exclusions(data):
    exclusions = data["exclusions"]
    if exclusions["build"] not in data["judged"]:
        raise ValueError("unknown excluded build")
    if sum(exclusions["programs"].values()) != exclusions["count"]:
        raise ValueError("changed exclusion count")
    for name, count in exclusions["programs"].items():
        if len(data["programs"][name]["output"]) != count:
            raise ValueError(f"{name}: changed exclusion count")


def diagnostic_text(record, build, directory):
    diagnostic = record.diagnostic.replace(str(directory) + os.sep, "")
    errors = scala_errors(diagnostic)
    if errors:
        return " / ".join((e["code"] or "error") + " " + " ".join(e["message"]) for e in errors)
    # teq's diagnostic header and its continuation, before the indented source excerpt.
    header = re.search(r"^.*?:\d+:\d+: error: (.*(?:\n[^ \t\n].*)*)", diagnostic, re.M)
    if header:
        return " ".join(header.group(1).splitlines())
    if build == "Scala.js" and not record.built:
        # The linker can visit missing definitions in different orders.
        classes = re.findall(r"^Referring to non-existent class (.+)$", diagnostic, re.M)
        if classes:
            return "Scala.js linker: missing class " + min(classes)
        if re.search(r"^Referring to non-existent method ", diagnostic, re.M):
            return "Scala.js linker reported missing methods"
    if record.built and build in ("js", "js-scala-library", "Scala.js"):
        # Node puts the exception between the source excerpt and the first stack frame.
        message, frame, _ = diagnostic.partition("\n    at ")
        if frame:
            return message.rsplit("\n\n", 1)[-1].strip()
    return next((line for line in diagnostic.splitlines()
                 if line and not line.startswith(("Warning: Only java properties", "NOTE: Picked up "))), "")


def outcome(record, build, directory):
    if record.built and not record.exit:
        return "accepted / " + " / ".join(line.replace("\t", " = ") for line in record.lines)
    phase = "run" if record.built else "build"
    return f"{phase} exit {record.exit}: {diagnostic_text(record, build, directory)}"


def compare(progs, out):
    data = json.loads(MANIFEST.read_text())
    if list(data["programs"]) != [p.name for p in progs]:
        raise ValueError("program inventory differs from manifest")
    if data["judged"] != [b for b in BUILDS if b != "Scala.js"] or data["beside"] != "Scala.js":
        raise ValueError("build inventory differs from manifest")
    check_exclusions(data)
    counts = {b: Counter() for b in BUILDS}
    faults = []
    with (out / "table.tsv").open("w") as cells, (out / "departures.tsv").open("w") as notes:
        table = csv.writer(cells, delimiter="\t", lineterminator="\n")
        details = csv.writer(notes, delimiter="\t", lineterminator="\n")
        table.writerow(("program", "cell", *BUILDS))
        details.writerow(("program", "build", "result"))
        for p in progs:
            exp = data["programs"][p.name]
            for path, content in gate_files(p, exp, p.name in data["exclusions"]["programs"]).items():
                if path.read_text() != content:
                    raise ValueError(f"{path}: differs from manifest or generator")
            keys = list(exp["output"]) if exp["accept"] else ["acceptance"]
            if exp["accept"] and keys != p.keys:
                raise ValueError(f"{p.name}: cell inventory differs from manifest")
            columns = []
            entry = None if exp["accept"] else scalac_entry(read_record(out, p, "scalac"), exp["errors"])
            for b in BUILDS:
                rec = read_record(out, p, b)
                if b == "scalac" and oracle(p, rec) != exp:
                    raise ValueError(f"{p.name}: scalac differs from manifest")
                exclusion = data["exclusions"]
                excluded = b == exclusion["build"] and p.name in exclusion["programs"]
                if exp["accept"]:
                    verdict = judge(exp["output"], rec, excluded)
                    if excluded and (rec.exit != 1 or exclusion["reason"] not in rec.diagnostic):
                        verdict[1].append("different exclusion reason")
                    observed = dict(line.split("\t", 1) for line in rec.lines if "\t" in line)
                    columns.append([observed.get(k, "excluded" if excluded and not rec.built else "missing") for k in keys])
                else:
                    right, line = refusal(entry, rec, b, out / p.name / b)
                    verdict = (Counter({"right" if right else "WRONG": 1}), [])
                    columns.append([outcome(rec, b, out / p.name / b)])
                    if not right:
                        details.writerow((p.name, b, line))
                counts[b].update(verdict[0])
                if not passed(verdict):
                    if b in data["judged"]:
                        faults.append((p.name, b))
                    if exp["accept"] and (not rec.built or rec.exit or verdict[1]):
                        details.writerow((p.name, b, outcome(rec, b, out / p.name / b) if rec.exit else ", ".join(verdict[1])))
            for i, k in enumerate(keys):
                table.writerow((p.name, k, *(c[i] for c in columns)))
    for b, c in counts.items():
        if b == data["beside"]:
            print(f"{b}: {c['right']} agree, {c['WRONG']} differ, {c['missing']} with no line")
            continue
        print(f"{b}: {c['right']} right, {c['WRONG']} WRONG, {c['missing']} missing, {c['excluded']} excluded")
    print(f"java_enum_table: {len(faults)} program/build departures")
    return bool(faults)


def keep_oracle(progs, out):
    """scalac's and Scala.js's records of `out`, their sample directory taken out of the diagnostics."""
    data = {}
    for p in progs:
        for b in ORACLE_BUILDS:
            rec = read_record(out, p, b)
            text = rec.diagnostic.replace(str(out / p.name / b) + os.sep, "")
            data.setdefault(p.name, {})[b] = {**vars(replace(rec, diagnostic=text)), "lines": list(rec.lines)}
    ORACLE.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


def gate(progs, out, teq, maven, update):
    """The four teq builds sampled into `out` beside the kept records, judged, and the two TSVs held to the tree's."""
    data = json.loads(ORACLE.read_text())
    if sorted(data) != sorted(p.name for p in progs):
        raise ValueError("the kept records' programs differ from the program inventory")
    for p in progs:
        for b in ORACLE_BUILDS:
            d = out / p.name / b
            d.mkdir(parents=True)
            (d / "Main.scala").write_text((f"//> using dep {STATUS_DEP}\n" if b == "scalac" and p.needs_status else "") + p.source)
            (d / "record.json").write_text(json.dumps(data[p.name][b]) + "\n")
        for b in BUILDS[2:]:
            (out / p.name / b / "record.json").write_text(json.dumps(vars(sample(p, b, out / p.name / b, teq, maven))) + "\n")
    compare(progs, out)
    moved = [name for name, kept in TSVS.items() if (out / name).read_text() != kept.read_text()]
    for name in moved:
        if update:
            TSVS[name].write_text((out / name).read_text())
        print(f"java_enum_table: {TSVS[name].name} {'rewritten' if update else 'DIFFERS from the tree'}")
    return 1 if moved and not update else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--self-test", action="store_true")
    action.add_argument("--sample", choices=BUILDS, help="build and run the selected programs")
    action.add_argument("--generate", action="store_true", help="write the manifest and gate cases from scalac samples")
    action.add_argument("--judge", action="store_true", help="compare all six builds and write the two TSVs")
    action.add_argument("--keep-oracle", action="store_true", help="store scalac's and Scala.js's records")
    action.add_argument("--check", action="store_true", help="the gate's line: teq's builds against the kept records")
    action.add_argument("--update", action="store_true", help="--check, rewriting the tree's two TSVs")
    parser.add_argument("--out", type=Path, default=ROOT / "out/java-enum")
    parser.add_argument("--teq", default=os.environ.get("TEQ", "target/fast/teq"))
    parser.add_argument("names", nargs="*", help="programs to sample (default: all)")
    args = parser.parse_args()
    self_test()
    if args.self_test:
        return 0
    progs = list(programs())
    out = args.out.resolve()
    default_cache = "Library/Caches/Coursier/v1" if sys.platform == "darwin" else ".cache/coursier/v1"
    cache = Path(os.environ.get("COURSIER_CACHE", Path.home() / default_cache))
    maven = cache / "https/repo1.maven.org/maven2"
    if args.sample:
        names = set(args.names)
        if names - {p.name for p in progs}:
            parser.error("unknown program")
        for p in progs:
            if names and p.name not in names:
                continue
            directory = out / p.name / args.sample
            record_path = directory / "record.json"
            record_path.unlink(missing_ok=True)
            record = sample(p, args.sample, directory, args.teq, maven)
            if args.sample == "scalac":
                oracle(p, record)
            record_path.write_text(json.dumps(vars(record)) + "\n")
            print(f"{p.name} {args.sample}: {'built' if record.built else 'refused'}, exit {record.exit}", flush=True)
    elif args.names:
        parser.error("only --sample takes program names")
    elif args.generate:
        regenerate(progs, out)
        print(f"generated {len(progs)} enum programs")
    elif args.judge:
        return int(compare(progs, out))
    elif args.keep_oracle:
        keep_oracle(progs, out)
    elif args.check or args.update:
        return gate(progs, out, args.teq, maven, args.update)
    return 0


if __name__ == "__main__":
    sys.exit(main())
