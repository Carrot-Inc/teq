"""universal_equality.py BASE OUT [HEAD] | --self-test. OUT must be new."""

import csv
import re
import subprocess
import sys
from pathlib import Path

KINDS = {
    "Byte": "(65: Byte)", "Short": "(65: Short)", "Char": "'A'", "Int": "65",
    "Long": "65L", "Float": "65.0f", "Double": "65.0", "BigInt": "BigInt(65)",
    "BigDecimal": "BigDecimal(65)", "Number": "new OwnNumber", "String": '"A"', "Null": "null",
}
GROUPS = {"integral": ("Byte", "Short", "Char", "Int", "Long"), "floating": ("Float", "Double"),
          "objects": ("BigInt", "BigDecimal", "Number", "String", "Null")}
VALUES = KINDS | {
    "F65.5": "65.5f", "D65.5": "65.5", "WideLong": "9007199254740993L", "WideDouble": "9007199254740992.0",
    "IntMax": "Int.MaxValue", "RoundedFloat": "2147483648.0f", "FNaN": "Float.NaN", "DNaN": "Double.NaN",
    "F-0": "-0.0f", "F+0": "0.0f", "D-0": "-0.0", "D+0": "0.0",
    # The two decimal strings round to the same Double. BigDecimal.equals also checks its decimal text.
    "MinDouble": "Double.MinPositiveValue", "BD5e-324": 'BigDecimal("5E-324")', "BD4.9e-324": 'BigDecimal("4.9E-324")',
    # ScalaNumber dispatch also reaches a decimal constructed with a lower precision than decimal(d).
    "BD5e-324-p1": 'BigDecimal("5E-324", new java.math.MathContext(1))',
    # Direct Long -> Float rounds up; rounding first through Double loses the deciding bit.
    "MidLong": "4611686293305294849L", "NextFloat": "4611686568183201792.0f",
}
EDGES = [("Char", "F65.5"), ("Char", "D65.5"), ("F65.5", "D65.5"), ("WideLong", "WideDouble"),
         ("IntMax", "RoundedFloat"), ("MidLong", "NextFloat"), ("FNaN", "FNaN"), ("DNaN", "DNaN"),
         ("FNaN", "DNaN"), ("F-0", "F+0"), ("D-0", "D+0"), ("F-0", "D+0"),
         ("MinDouble", "BD5e-324"), ("MinDouble", "BD4.9e-324"), ("MinDouble", "BD5e-324-p1")]
DECIMALS = ("BigDecimal", "BD5e-324", "BD4.9e-324", "BD5e-324-p1")
FLOATING = ("Float", "Double", "F65.5", "D65.5", "WideDouble", "RoundedFloat", "FNaN", "DNaN",
            "F-0", "F+0", "D-0", "D+0", "MinDouble", "NextFloat")
DOUBLE_TEXT = ("Double.MinPositiveValue", "2 * Double.MinPositiveValue", "1e23", "2e-323", "0.001", "1.0E-5",
               "9.9E-324", "5e-324 * 3", "1e22", "4.35E-322")
TARGETS = ("jvm", "interp", "js", "stdlib")
FIELDS = ("==", "hashesAgree", "leftHash", "rightHash")

CONTEXTS = {"p1": "new MathContext(1)", "p2": "new MathContext(2)",
            "decimal32": "MathContext.DECIMAL32", "unlimited": "MathContext.UNLIMITED"}
DECIMAL_STRINGS = ("5E-324", "4.9E-324", "0.1", "1E23", "0.10000000149011612")
CONTEXT_NUMBERS = {"MinDouble": "Double.MinPositiveValue", "D0.1": "0.1", "D1e23": "1e23", "F0.1": "0.1f"}


# The cells in which the Float's decimal digits change the answer.
FLOAT_TEXT = {
    ("BD0.1-p1", "isDecimalFloat"),
    ("BD1E23-p1", "isDecimalFloat"),
    ("BD0.10000000149011612-p1", "isDecimalFloat"),
    ("BDdecimal(0.1f)-p1", "isDecimalFloat"),
    ("BD0.1-p2", "isDecimalFloat"),
    ("BD1E23-p2", "isDecimalFloat"),
    ("BD0.10000000149011612-p2", "isDecimalFloat"),
    ("BDdecimal(0.1f)-p2", "isDecimalFloat"),
    ("BD0.1-decimal32", "isDecimalFloat"),
    ("BD1E23-decimal32", "isDecimalFloat"),
    ("BD0.10000000149011612-decimal32", "isDecimalFloat"),
    ("BDdecimal(0.1f)-decimal32", "isDecimalFloat"),
    ("BD0.1-unlimited", "isDecimalFloat"),
    ("BD1E23-unlimited", "isDecimalFloat"),
    ("BD0.10000000149011612-unlimited", "isDecimalFloat"),
    ("BDdecimal(0.1f)-unlimited/MinDouble", "leftHash"),
    ("MinDouble/BDdecimal(0.1f)-unlimited", "rightHash"),
    ("BDdecimal(0.1f)-unlimited/D0.1", "=="),
    ("BDdecimal(0.1f)-unlimited/D0.1", "hashesAgree"),
    ("BDdecimal(0.1f)-unlimited/D0.1", "leftHash"),
    ("D0.1/BDdecimal(0.1f)-unlimited", "=="),
    ("D0.1/BDdecimal(0.1f)-unlimited", "hashesAgree"),
    ("D0.1/BDdecimal(0.1f)-unlimited", "rightHash"),
    ("BDdecimal(0.1f)-unlimited/D1e23", "leftHash"),
    ("D1e23/BDdecimal(0.1f)-unlimited", "rightHash"),
    ("BDdecimal(0.1f)-unlimited/F0.1", "=="),
    ("BDdecimal(0.1f)-unlimited/F0.1", "hashesAgree"),
    ("BDdecimal(0.1f)-unlimited/F0.1", "leftHash"),
    ("F0.1/BDdecimal(0.1f)-unlimited", "=="),
    ("F0.1/BDdecimal(0.1f)-unlimited", "hashesAgree"),
    ("F0.1/BDdecimal(0.1f)-unlimited", "rightHash"),
}

SAME = "  def same(a: Any, b: Any): Boolean = a == b"
HEADER = SAME + """
  def show(label: String, a: Any, b: Any): Unit =
    println(label + " " + same(a, b) + " " + (a.## == b.##) + " " + a.## + " " + b.##)
"""
NUMBER = """  final class OwnNumber extends java.lang.Number:
    override def intValue(): Int = 65
    override def longValue(): Long = 65L
    override def floatValue(): Float = 65.0f
    override def doubleValue(): Double = 65.0
    override def equals(other: Any): Boolean = other match
      case _: Int | _: Char | _: BigInt | _: OwnNumber => true
      case _ => false
    override def hashCode(): Int = 65
"""
ANCESTRY = """  def parent(n: java.lang.Number): String = "Number"
  def parent(n: scala.math.ScalaNumber): String = "ScalaNumber"

  def ancestry(label: String, a: Any): Unit =
    println(label + "/ScalaNumber " + a.isInstanceOf[scala.math.ScalaNumber])
    println(label + "/java.lang.Number " + a.isInstanceOf[java.lang.Number])
    val number = a match
      case n: java.lang.Number => "Number"
      case _ => "miss"
    println(label + "/numberMatch " + number)
    val specific = a match
      case n: scala.math.ScalaNumber => "ScalaNumber"
      case n: java.lang.Number => "Number"
      case _ => "miss"
    println(label + "/scalaFirst " + specific)
    val general = (a: @unchecked) match
      case n: java.lang.Number => "Number"
      case n: scala.math.ScalaNumber => "ScalaNumber"
      case _ => "miss"
    println(label + "/numberFirst " + general)
    val underlying = a match
      case n: scala.math.ScalaNumber => n.underlying().toString
      case _ => "miss"
    println(label + "/underlying " + underlying)
"""


OWN_SCALA_NUMBER = """  final class OwnScalaNumber extends scala.math.ScalaNumber:
    override def underlying(): AnyRef = this
    override def isWhole(): Boolean = true
    override def intValue(): Int = 65
    override def longValue(): Long = 65L
    override def floatValue(): Float = 65.0f
    override def doubleValue(): Double = 65.0
    override def equals(other: Any): Boolean = other match
      case _: Int | _: Char => true
      case _ => false
    override def hashCode(): Int = 65
"""


def programs():
    for group in (*GROUPS, "edges", "decimal_pairs", "decimal_text", "decimal_contexts", "float_text", "ancestry", "scala_number", "map_keys"):
        name = "universal_equality_" + group
        keys = []
        lines = ["// BoxesRunTime compares by the wider boxed kind and dispatches to ScalaNumber.equals.",
                 "// JavaScript represents Char as String and shares a number representation across boxed kinds.",
                 "object " + name + ":"]
        if group == "ancestry":
            lines[:2] = ["// BigInt and BigDecimal inherit ScalaNumber for type tests, overloads and virtual calls."]
        if group == "decimal_pairs":
            lines[:2] = ["// BigDecimal compares the Double's decimal digits and hashes a decimal Double by its value.",
                         "// JavaScript shares the boxed Float and Double representation and their hash."]
        if group == "scala_number":
            lines[:2] = ["// A user-defined ScalaNumber supplies equals against an Int or Char in either order.",
                         "// On JavaScript a Char on the left is a string."]
        if group in GROUPS:
            lines += [NUMBER, HEADER, "  def compareAll(label: String, a: Any): Unit ="]
            for right, expr in KINDS.items():
                lines.append(f'    show(label + "/{right}", a, {expr})')
            lines.append("  def main(args: Array[String]): Unit =")
            for left in GROUPS[group]:
                lines.append(f'    compareAll("{left}", {KINDS[left]})')
                keys.extend(left + "/" + right for right in KINDS)
        elif group in ("edges", "decimal_pairs", "scala_number"):
            pairs = EDGES
            values = VALUES
            if group == "decimal_pairs":
                pairs = [(d, f) for d in DECIMALS for f in FLOATING
                         if not (d in KINDS and f in KINDS) and (f, d) not in EDGES]
            if group == "scala_number":
                lines.append(OWN_SCALA_NUMBER)
                pairs = [("OwnScalaNumber", "Int"), ("OwnScalaNumber", "Char")]
                values = VALUES | {"OwnScalaNumber": "new OwnScalaNumber"}
            lines += [HEADER, "  def main(args: Array[String]): Unit ="]
            for a, b in pairs:
                for left, right in dict.fromkeys([(a, b), (b, a)]):
                    keys.append(left + "/" + right)
                    lines.append(f'    show("{keys[-1]}", {values[left]}, {values[right]})')
        elif group == "decimal_text":
            lines[:2] = ["// BigDecimal takes the JDK decimal representation, including for subnormal Doubles.",
                         "// On JavaScript the scala-library body reads the platform's Double.toString."]
            lines += ["  def show(label: String, d: Double): Unit =",
                      '    println(label + "/apply " + BigDecimal(d).toString)',
                      '    println(label + "/decimal " + BigDecimal.decimal(d).toString)',
                      "  def main(args: Array[String]): Unit ="]
            for expr in DOUBLE_TEXT:
                for sign in ("", "-"):
                    label = sign + expr.replace(" ", "")
                    lines.append(f'    show("{label}", {sign}({expr}))')
                    keys.extend([label + "/apply", label + "/decimal"])
        elif group in ("decimal_contexts", "float_text"):
            float_text = group == "float_text"
            lines[:2] = (["//> using platform js",
                          "// Float.toString supplies the decimal digits in decimal(Float, mc) and isDecimalFloat.",
                          "// Scala.js prints the widened value. The lean std lacks the isDecimalFloat member."]
                         if float_text else
                         ["// BigDecimal.equals and isDecimalDouble convert in the default MathContext.",
                          "// The boxed primitive's own hash is independent of the decimal's construction."])
            lines.append(SAME if float_text else HEADER)
            if float_text:
                lines += ['  extension (a: Any) def isDecimalFloat: String = "missing"',
                          "  def compare(label: String, d: Any, kind: String, n: Any): Unit =",
                          '    println(label + "/" + kind + "/== " + same(d, n))',
                          '    println(label + "/" + kind + "/hashesAgree " + (d.## == n.##))',
                          '    println(label + "/" + kind + "/leftHash " + d.##)',
                          '    println(kind + "/" + label + "/== " + same(n, d))',
                          '    println(kind + "/" + label + "/hashesAgree " + (n.## == d.##))',
                          '    println(kind + "/" + label + "/rightHash " + d.##)']
            else:
                lines += ["  def primitiveHash(label: String, kind: String, n: Any): Unit =",
                          '    println(label + "/" + kind + "/rightHash " + n.##)',
                          '    println(kind + "/" + label + "/leftHash " + n.##)']
            lines.append("  def check(label: String, d: BigDecimal): Unit =")
            predicate = "isDecimalFloat" if float_text else "isDecimalDouble"
            lines.append(f'    println(label + "/{predicate} " + d.{predicate})')
            if not float_text:
                for kind, value in CONTEXT_NUMBERS.items():
                    lines += [f'    show(label + "/{kind}", d, {value})', f'    show("{kind}/" + label, {value}, d)']
            lines.append("  def fromFloat(label: String" + (", d: BigDecimal" if float_text else "") + "): Unit =")
            if float_text:
                lines += ['    println(label + "/isDecimalDouble " + d.isDecimalDouble)', "    check(label, d)"]
            for kind, value in CONTEXT_NUMBERS.items():
                method = "compare(label, d" if float_text else "primitiveHash(label"
                lines.append(f'    {method}, "{kind}", {value})')
            lines += ["  def main(args: Array[String]): Unit =", "    import java.math.MathContext"]
            for context, mc in CONTEXTS.items():
                for value in DECIMAL_STRINGS:
                    label = f"BD{value}-{context}"
                    lines.append(f'    check("{label}", BigDecimal("{value}", {mc}))')
                    keys.append(label + "/" + predicate)
                    if not float_text:
                        for kind in CONTEXT_NUMBERS:
                            keys.extend([label + "/" + kind, kind + "/" + label])
                label = f"BDdecimal(0.1f)-{context}"
                arg = f", BigDecimal.decimal(0.1f, {mc})" if float_text else ""
                lines.append(f'    fromFloat("{label}"{arg})')
                if float_text:
                    keys.extend(label + "/" + pred for pred in ("isDecimalDouble", "isDecimalFloat"))
                for kind in CONTEXT_NUMBERS:
                    for pair, dh, nh in [(label + "/" + kind, "leftHash", "rightHash"),
                                         (kind + "/" + label, "rightHash", "leftHash")]:
                        keys.extend(pair + "/" + f for f in (("==", "hashesAgree", dh) if float_text else (nh,)))
        elif group == "map_keys":
            lines[:2] = ["// Cross-kind lookup compares a boxed Int key with Long, Double and Char keys.",
                         "// On JavaScript Char is a string and lean Map stores Long keys as bigints."]
            lines += ["  def main(args: Array[String]): Unit =", "    val m = Map[Any, Int](65 -> 1)"]
            for kind in ("Long", "Double", "Char"):
                keys.append(kind + "/lookup")
                lines.append(f'    println("{keys[-1]} " + m.get({KINDS[kind]}))')
        else:
            lines += [ANCESTRY, "  def main(args: Array[String]): Unit ="]
            for kind in ("BigInt", "BigDecimal", "Int"):
                lines.append(f'    ancestry("{kind}", {KINDS[kind]})')
                keys.extend(kind + "/" + check for check in ("ScalaNumber", "java.lang.Number", "numberMatch",
                                                             "scalaFirst", "numberFirst", "underlying"))
                if kind != "Int":
                    lines.append(f'    println("{kind}/overload " + parent({KINDS[kind]}))')
                    keys.append(kind + "/overload")
        yield name, "\n".join(lines) + "\n", keys


def read_rows(output, keys):
    rows = {}
    for line in output.splitlines():
        cells = line.split()
        if not cells or cells[0] in rows or cells[0] not in keys:
            raise ValueError(f"unexpected record {line!r}")
        key, *values = cells
        check = key.rsplit("/", 1)[1]
        ancestry = {"ScalaNumber": ("true", "false"), "java.lang.Number": ("true", "false"),
                    "underlying": ("65", "miss"), "overload": ("Number", "ScalaNumber"),
                    "numberMatch": ("Number", "miss"), "scalaFirst": ("ScalaNumber", "Number", "miss"),
                    "numberFirst": ("ScalaNumber", "Number", "miss"), "lookup": ("Some(1)", "None")}
        if check in ("apply", "decimal"):
            valid = len(values) == 1 and re.fullmatch(r"-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?", values[0])
        elif check in ("isDecimalFloat", "isDecimalDouble"):
            valid = values in (["true"], ["false"]) or (check == "isDecimalFloat" and values == ["missing"])
        elif check in FIELDS:
            valid = (len(values) == 1 and (values[0] in ("true", "false") if check in FIELDS[:2]
                                            else re.fullmatch(r"-?\d+", values[0])))
        elif check in ancestry:
            valid = len(values) == 1 and values[0] in ancestry[check]
        else:
            valid = (len(values) == 4 and all(v in ("true", "false") for v in values[:2])
                     and all(re.fullmatch(r"-?\d+", v) for v in values[2:])
                     and (values[1] == "true") == (values[2] == values[3]))
        if not valid:
            raise ValueError(f"malformed record {line!r}")
        rows[key] = values
    if list(rows) != keys:
        raise ValueError("records missing or out of order")
    return rows


def cell(key, values, index):
    return (key, FIELDS[index]) if len(values) == 4 else tuple(key.rsplit("/", 1))


def judge(cell_id, target):
    return "Scala.js" if cell_id in FLOAT_TEXT and target in ("js", "stdlib") else "scalac"


def checked_answer(cell_id, target, recorded, scalac, scalajs):
    if recorded != judge(cell_id, target):
        raise ValueError(f"{cell_id} on {target}: wrong judge {recorded}")
    if recorded == "Scala.js":
        if not scalajs:
            raise ValueError(f"{cell_id}: missing Scala.js measurement")
        return scalajs
    return scalac


def move(oracle, base, head, judged_by="scalac"):
    if base == head:
        return ""
    if base == oracle:
        return "RIGHT -> WRONG"
    return f"to {judged_by}" if head == oracle else "still wrong"


# The opposite order distinguishes a symmetric answer from missed ScalaNumber dispatch.
FORWARD = "F0.1/BDdecimal(0.1f)-unlimited"
REVERSE = "BDdecimal(0.1f)-unlimited/F0.1"


def witness_note(target, cell_id, base):
    if target != "js" or cell_id not in ((FORWARD, "=="), (REVERSE, "==")):
        return ""
    forward = base[FORWARD + "/=="][0]
    reverse = base[REVERSE + "/=="][0]
    if (forward, reverse) != ("false", "true"):
        return ""
    return ("RIGHT BY ACCIDENT against scalac (reverse true)" if cell_id[0] == FORWARD else
            "reverse true (forward false, RIGHT BY ACCIDENT against scalac)")


def self_test():
    key = "Int/Float"
    good = key + " true true 65 65"
    read_rows(good, [key])
    bad = ["", good + "\n" + good, good.replace(key, "Float/Int"), good[:-3], good.replace("true", "x"),
           good.replace("true 65", "false 65"), good + " 0"]
    for record in bad:
        try:
            read_rows(record, [key])
        except ValueError:
            continue
        raise ValueError(f"accepted planted record {record!r}")
    try:
        read_rows("Int/Number true", ["Int/Number"])
    except ValueError:
        pass
    else:
        raise ValueError("accepted truncated Number comparison")
    # Equality was wrong already, but a correct hash in the very same row regressed.
    oracle = ["true", "true", "65", "65"]
    base = ["false", "true", "65", "65"]
    head = ["true", "false", "65", "64"]
    assert [move(*v) for v in zip(oracle, base, head)] == ["to scalac", "RIGHT -> WRONG", "", "RIGHT -> WRONG"]
    witness = (FORWARD, "==")
    assert checked_answer(witness, "js", "Scala.js", "false", "true") == "true"
    assert checked_answer(witness, "jvm", "scalac", "false", "true") == "false"
    for cell_id, wrong in [(witness, "scalac"), ((witness[0], "leftHash"), "Scala.js")]:
        try:
            checked_answer(cell_id, "js", wrong, "false", "true")
        except ValueError:
            continue
        raise ValueError(f"accepted planted judge {wrong} for {cell_id}")
    # A process that fails, is killed or reaches its bound fails the run, whichever side it is.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "plant"
        for label, cmd, bound in (("failed", ["false"], 60), ("killed", ["sh", "-c", "kill -9 $$"], 60),
                                  ("timed out", ["sleep", "30"], 1)):
            try:
                run(cmd, record, bound)
            except (RuntimeError, subprocess.TimeoutExpired):
                continue
            raise ValueError(f"accepted a {label} process")
    print(f"universal equality: {len(bad) + 1} planted bad records rejected, planted hash regressions detected, 2 wrong judges rejected, "
          "a failed, a killed and a timed-out process rejected", flush=True)


def run(cmd, record, bound=120):
    """A command's output; any other end than exit 0 FAILS THE RUN: a nonzero exit, a signal, or the bound reached
    (`subprocess.TimeoutExpired`)."""
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=bound)
    record.with_suffix(".out").write_text(result.stdout)
    record.with_suffix(".err").write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f"{record}: exit {result.returncode}, see {record}.err")
    return result.stdout


def measure(binpath, mode, src, root, jar):
    root.mkdir(parents=True)
    if mode == "interp":
        return run([binpath, "interp", src], root / "run")
    args = [binpath, "compiler", "build", src]
    if mode == "jvm":
        product = root / "out.jar"
        args += ["--target", "jvm", "--std=scala-library", "--classpath", jar]
        launch = ["java", "-Xverify:all", "-cp", f"{product}:{jar}", src.stem]
    else:
        product = root / "out.js"
        if mode == "stdlib":
            args += ["--std=scala-library"]
        launch = ["node", product]
    run(args + ["-o", product], root / "build")
    return run(launch, root / "run")


def judge_target(oracle, js_oracle, target, runs):
    for key in oracle:
        for i, expected in enumerate(oracle[key]):
            values = [rows[key][i] for rows in runs]
            cell_id = cell(key, oracle[key], i)
            recorded = judge(cell_id, target)
            js_value = js_oracle[key][i] if js_oracle else ""
            answer = checked_answer(cell_id, target, recorded, expected, js_value)
            if js_oracle and target in ("js", "stdlib") and js_value != answer:
                raise ValueError(f"{cell_id}: Scala.js case expectation differs from its {recorded} judge")
            change = move(answer, *values, recorded) if len(runs) == 2 else ""
            note = witness_note(target, cell_id, runs[0])
            yield [*cell_id, expected, js_value, recorded, target, *values, change, note]


def measure_program(root, name, source, keys, binaries, jar):
    d = root / name
    d.mkdir()
    src = d / (name + ".scala")
    src.write_text(source)
    cli = ["scala-cli", "run", "-S", "3.8.4", "--server=false", "--jvm", "system"]
    output = run([*cli, "--platform", "jvm", src], d / "oracle")
    oracle = read_rows(output, keys)
    platform_js = source.startswith("//> using platform js\n")
    js_oracle = {}
    if platform_js:
        js_output = run([*cli, "--js", src], d / "scalajs")
        js_oracle = read_rows(js_output, keys)
        (d / "jvm-expected").mkdir()
        (d / "jvm-expected" / (name + ".expected")).write_text(output)
        src.with_suffix(".expected").write_text(js_output)
    else:
        src.with_suffix(".expected").write_text(output)
    for target in TARGETS:
        runs = [read_rows(measure(binary, target, src, d / side / target, jar), keys)
                for side, binary in binaries.items()]
        yield from judge_target(oracle, js_oracle, target, runs)


def main(base, out, head=None):
    self_test()
    root = Path(out).resolve()
    root.mkdir(parents=True)
    jar = subprocess.check_output(["bash", "-c", ". tests/support/jars.sh; jar_of scala-library"],
                                  text=True, timeout=60).strip()
    binaries = {"base": base}
    if head:
        binaries["head"] = head
    regressions = 0
    seen_float_text = set()
    with (root / "table.tsv").open("w") as f:
        table = csv.writer(f, delimiter="\t", lineterminator="\n")
        table.writerow(["pair", "field", "scalac", "Scala.js", "judge", "target", *binaries, "move", "note"])
        for name, source, keys in programs():
            for row in measure_program(root, name, source, keys, binaries, jar):
                pair, field, _, _, recorded, *_ = row
                if recorded == "Scala.js":
                    seen_float_text.add((pair, field))
                regressions += row[-2] == "RIGHT -> WRONG"
                table.writerow(row)
    if seen_float_text != FLOAT_TEXT:
        raise ValueError(f"missing Float-text cells: {sorted(FLOAT_TEXT - seen_float_text)}")
    print(f"universal equality: {sum(len(keys) for _, _, keys in programs())} rows on {len(TARGETS)} targets"
          + (f", {regressions} RIGHT -> WRONG" if head else ", base recorded"))
    return bool(regressions)


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) in (3, 4):
        sys.exit(main(*sys.argv[1:]))
    else:
        sys.exit(__doc__)
