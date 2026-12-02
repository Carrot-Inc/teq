#!/usr/bin/env python3
"""tests/extension-members/gen_overriding.py: the overriding relation's table (prs, Step 0, 2026-12-02): pairs of a
parent's member and a child's, held to scalac 3.8.4. Each case is generated with the child's member marked `override`
and without it:
- a run cell, programs/prs_ov_<case>_<mark>/ (sources.txt: prs/overriding): which body a call reaches through the
  child's type and the parent's, on the interpreter, JavaScript and the JVM (a program scalac refuses is judged as a
  negative);
- a diagnostics cell, special/diag/ov_<case>_<mark>/: which error scalac reports (line, level, message), against teq's
  check.
The shapes are the Step 0 plan's (owner-shared/prs/overriding-relation/step0-plan.md): dotty's matchesType
(TypeComparer 2373-2405) and matchingMethodParams (2409-2435), the erased signature compared first
(Denotations.matchesLoosely 1037), conformance as Types.overrides (1242)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent

# case: (parent's member, child's member without its mark, calls through the child `b` and the parent `a`)
CASES = {
    "same": ("def f(x: Int): Int = 1", "def f(x: Int): Int = 2", ["b.f(0)", "a.f(0)"]),
    "param_differs": ("def f(x: Int): Int = 1", "def f(x: String): Int = 2", ["b.f(0)", "a.f(0)", "b.f(\"s\")"]),
    "param_alias": ("def f(x: Int): Int = 1", "def f(x: N): Int = 2", ["b.f(0)", "a.f(0)"]),
    "result_covariant": ("def f(x: Int): Any = 1", "def f(x: Int): Int = 2", ["b.f(0)", "a.f(0)"]),
    "result_unrelated": ("def f(x: Int): Int = 1", "def f(x: Int): String = \"2\"", ["b.f(0)", "a.f(0)"]),
    "using_over_using": ("def f(using x: Int): Int = 1", "def f(using x: Int): Int = 2", ["{ given Int = 0; b.f }", "{ given Int = 0; a.f }"]),
    "explicit_over_using": ("def f(using x: Int): Int = 1", "def f(x: Int): Int = 2", ["b.f(0)", "{ given Int = 0; a.f }"]),
    "using_over_explicit": ("def f(x: Int): Int = 1", "def f(using x: Int): Int = 2", ["{ given Int = 0; b.f }", "a.f(0)"]),
    "implicit_over_using": ("def f(using x: Int): Int = 1", "def f(implicit x: Int): Int = 2", ["{ given Int = 0; b.f }", "{ given Int = 0; a.f }"]),
    "by_name_over_value": ("def f(x: Int): Int = 1", "def f(x: => Int): Int = 2", ["b.f(0)", "a.f(0)"]),
    "repeated_over_seq": ("def f(x: Seq[Int]): Int = 1", "def f(x: Int*): Int = 2", ["b.f(0)", "a.f(Seq(0))"]),
    "nullary_over_empty": ("def f(): Int = 1", "def f: Int = 2", ["b.f", "a.f()"]),
    "empty_over_nullary": ("def f: Int = 1", "def f(): Int = 2", ["b.f()", "a.f"]),
    "two_clauses_split": ("def f(x: Int)(y: Int): Int = 1", "def f(x: Int, y: Int): Int = 2", ["b.f(0, 0)", "a.f(0)(0)"]),
    "poly_same": ("def f[T](x: T): Int = 1", "def f[U](x: U): Int = 2", ["b.f(0)", "a.f(0)"]),
    "poly_count": ("def f[T](x: Int): Int = 1", "def f[T, U](x: Int): Int = 2", ["b.f[Int, Int](0)", "a.f[Int](0)"]),
    "poly_vs_mono": ("def f[T](x: Int): Int = 1", "def f(x: Int): Int = 2", ["b.f(0)", "a.f[Int](0)"]),
    "bound_widened": ("def f[T <: String](x: Int): Int = 1", "def f[T <: AnyRef](x: Int): Int = 2", ["b.f[String](0)", "a.f[String](0)"]),
    "bound_narrowed": ("def f[T <: AnyRef](x: Int): Int = 1", "def f[T <: String](x: Int): Int = 2", ["b.f[String](0)", "a.f[String](0)"]),
    "bound_in_param_widened": ("def f[T <: String](x: T): Int = 1", "def f[T <: AnyRef](x: T): Int = 2", ["b.f(\"s\")", "a.f(\"s\")"]),
    "bound_in_param_erase_alike": ("def f[T <: Serializable](x: T): Int = 1", "def f[T <: Serializable & Comparable[?]](x: T): Int = 2", ["b.f(\"s\")", "a.f(\"s\")"]),
    "dependent_param": ("def f(c: Ctx)(x: c.T): Int = 1", "def f(d: Ctx)(x: d.T): Int = 2", ["b.f(Ctx0)(0)", "a.f(Ctx0)(0)"]),
    "val_over_def": ("def f: Int = 1", "val f: Int = 2", ["b.f", "a.f"]),
    "def_over_val": ("val f: Int = 1", "def f: Int = 2", ["b.f", "a.f"]),
    "returns_own_class": ("def f(x: Int): P = this", "def f(x: Int): C = this", ["b.f(0).name", "a.f(0).name"]),
    "private_parent": ("private def f(x: Int): Int = 1\n  def callF: Int = f(0)", "def f(x: Int): Int = 2", ["b.f(0)", "a.callF"]),
    "target_name": ("@scala.annotation.targetName(\"g\") def f(x: Int): Int = 1", "@scala.annotation.targetName(\"g\") def f(x: Int): Int = 2", ["b.f(0)", "a.f(0)"]),
    "target_name_differs": ("@scala.annotation.targetName(\"g\") def f(x: Int): Int = 1", "def f(x: Int): Int = 2", ["b.f(0)", "a.f(0)"]),
    # an operator's JVM name is its encoded name (`$plus`): the descriptors leg reads the JVM's members, not the source's
    "operator_name": ("def +(x: Int): Int = 1", "def +(x: Int): Int = 2", ["b + 0", "a + 0"]),
}

PRELUDE = {
    "param_alias": "type N = Int\n",
    "dependent_param": "trait Ctx { type T }\nobject Ctx0 extends Ctx { type T = Int }\n",
}


def program(case, mark):
    parent, child, calls = CASES[case]
    pre = PRELUDE.get(case, "")
    kind_p = "class P" if case in ("returns_own_class",) else "trait P"
    extra = "  def name: String = \"P\"\n" if case == "returns_own_class" else ""
    cextra = "  override def name: String = \"C\"\n" if case == "returns_own_class" else ""
    m = "override " if mark == "override" else ""
    # the mark after the child's annotations (`@targetName(...) override def f`)
    lines = child.split("\n")
    first = lines[0]
    if first.startswith("@"):
        ann, rest = first.split(" ", 1)
        first = f"{ann} {m}{rest}"
    else:
        first = m + first
    child_decl = "\n  ".join([first] + lines[1:])
    body = "\n".join(f"    println({c})" for c in calls)
    return (pre + f"{kind_p}:\n{extra}  {parent}\n"
            f"class C extends P:\n{cextra}  {child_decl}\n"
            "object Main:\n  def main(args: Array[String]): Unit =\n"
            "    val b = new C\n    val a: P = b\n" + body + "\n")


def main():
    n = 0
    for case in CASES:
        for mark in ("override", "plain"):
            src = program(case, mark)
            d = HERE / "programs" / f"prs_ov_{case}_{mark}"
            d.mkdir(parents=True, exist_ok=True)
            (d / "Main.scala").write_text(src)
            (d / "sources.txt").write_text("prs/overriding\n")
            # the JVM classes' descriptors of the members it declares, against scalac's (run.py's `descriptors` leg)
            (d / "descriptors").write_text("")
            g = HERE / "special" / "diag" / f"ov_{case}_{mark}"
            g.mkdir(parents=True, exist_ok=True)
            (g / "Main.scala").write_text(src)
            n += 1
    print(f"{n} programs, {n} diagnostics cells")


if __name__ == "__main__":
    main()
