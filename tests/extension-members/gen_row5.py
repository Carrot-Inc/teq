#!/usr/bin/env python3
"""tests/extension-members/gen_row5.py: the programs of row 5 of the extension-members plan, override matching as dotty's
`TypeComparer.matchesType` (core/TypeComparer.scala:2373-2405): implicitness ignored when two method types are matched,
a polymorphic method matched on its count of type parameters with the bounds left to conformance (`Type.overrides`), and
a using clause against no clause at all still two members. Generated, one program a case and a form (an ordinary
method, an extension method), into programs/prs_row5_<form>_<case>/ (sources.txt: prs/row5), and the two-module pair
into special/mod/row5_<form>_across/. Each program calls through the base and prints what runs; scalac's run is the
oracle (a case scalac refuses is judged as a negative)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent


def member(form, name, tparams, clauses, result, body, mods=""):
    """A method or an extension method of one receiver clause `(x: Int)`, its other clauses after it."""
    tp = f"[{tparams}]" if tparams else ""
    if form == "plain":
        return f"  {mods}def {name}{tp}(x: Int){clauses}: {result} = {body}\n"
    return f"  extension (x: Int) {mods}def {name}{tp}{clauses}: {result} = {body}\n"


def program(form, case):
    """(source, note): one program of `case` in `form`."""
    head = "object Main:\n  def main(args: Array[String]): Unit =\n"
    if case == "using_over_explicit":  # the base takes its clause explicitly, the override as a using clause (#55)
        base = member(form, "f", "", "(y: Int)", "Int", "10")
        over = member(form, "f", "", "(using y: Int)", "Int", "20", "override ")
        call = "    val a: A = new B\n    println(a.f(2)(3))\n"
    elif case == "explicit_over_using":  # the reverse: a using clause in the base, an explicit one in the override
        base = member(form, "f", "", "(using y: Int)", "Int", "10")
        over = member(form, "f", "", "(y: Int)", "Int", "20", "override ")
        call = "    val a: A = new B\n    given Int = 3\n    println(a.f(2))\n"
    elif case in ("bound_widened", "bound_narrowed", "bound_unrelated"):  # a type parameter's bound (#54)
        b, o = {"bound_widened": ("String", "AnyRef"), "bound_narrowed": ("AnyRef", "String"), "bound_unrelated": ("String", "Number")}[case]
        base = member(form, "f", f"T <: {b}", "", "Int", "10")
        over = member(form, "f", f"T <: {o}", "", "Int", "20", "override ")
        arg = "String" if b == "String" else "AnyRef"
        call = f"    val a: A = new B\n    println(a.f[{arg}](2))\n" if form == "plain" else f"    val a: A = new B\n    import a.*\n    println(2.f[{arg}])\n"
    elif case == "tparam_count":  # one type parameter against two: no pair, so the override overrides nothing
        base = member(form, "f", "T", "", "Int", "10")
        over = member(form, "f", "T, U", "", "Int", "20", "override ")
        call = "    val a: A = new B\n    println(a.f[Int](2))\n" if form == "plain" else "    val a: A = new B\n    import a.*\n    println(2.f[Int])\n"
    elif case == "compose_pair":  # compose[G](using ..) beside compose[G]: two members, the override pairs with one
        base = member(form, "compose", "G", "(using o: Ordering[G])", "Int", "1") + member(form, "compose", "G", "", "Int", "2")
        over = member(form, "compose", "G", "", "Int", "20", "override ")
        if form == "plain":
            call = "    val a: A = new B\n    println(a.compose[Int](2))\n    println(a.compose[Int](2)(using Ordering.Int))\n"
        else:
            call = "    val a: A = new B\n    import a.*\n    println(2.compose[Int])\n    println(2.compose[Int](using Ordering.Int))\n"
    else:
        raise ValueError(case)
    return f"trait A:\n{base}class B extends A:\n{over}{head}{call}"


CASES = ("using_over_explicit", "explicit_over_using", "bound_widened", "bound_narrowed", "bound_unrelated", "tparam_count", "compose_pair")
n = 0
for form in ("plain", "ext"):
    for case in CASES:
        d = HERE / "programs" / f"prs_row5_{form}_{case}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "Main.scala").write_text(program(form, case))
        (d / "sources.txt").write_text("prs/row5\n")
        n += 1
    # the pair across two separately compiled modules: the base explicit in the library, the override's using clause in
    # the use (both producer orders, special.py's two-module legs)
    d = HERE / "special" / "mod" / f"row5_{form}_across"
    (d / "lib").mkdir(parents=True, exist_ok=True)
    (d / "use").mkdir(parents=True, exist_ok=True)
    (d / "lib" / "Lib.scala").write_text(f"package row5{form}\ntrait A:\n" + member(form, "f", "", "(y: Int)", "Int", "10"))
    (d / "use" / "Main.scala").write_text(f"import row5{form}.A\nclass B extends A:\n" + member(form, "f", "", "(using y: Int)", "Int", "20", "override ")
                                          + "object Main:\n  def main(args: Array[String]): Unit =\n    val a: A = new B\n    println(a.f(2)(3))\n")
    (d / "entry.txt").write_text("Main\n")
print(f"row 5: {n} programs, 2 two-module cells")
