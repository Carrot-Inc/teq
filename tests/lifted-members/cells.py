"""The cells of the lifted-members table: one small closed program a mechanism of lifting and a neighbour, each
printing a value that depends on what runs (`lm_<name>.run`), and the lifted fixtures of tests/support/abi as they
are (`abi_<name>`). `cells()` gives (id, {file name: text}, main class or None)."""
from pathlib import Path

ABI = Path(__file__).resolve().parents[1] / "support" / "abi"
ABI_FIXTURES = ["lazy_local_class_names", "lifted_applied_inline_lambda", "lifted_applied_lambda", "lifted_case_apply_block",
                "lifted_class_literal_block", "lifted_dead_branch_return", "lifted_dead_branch_this_capture",
                "lifted_dead_branch_var_capture", "lifted_local_class_dead_branch_capture", "lifted_pure_closure_return",
                "lifted_pure_closure_var_box", "lifted_written_dollar_names"]

CELLS = {
    "closure_val": """
def f(xs: List[Int]): List[Int] = { val k = 3; xs.map(x => x + k) }
@main def run(): Unit = println(f(List(1, 2)))
""",
    "closure_var": """
def f(xs: List[Int]): Int = { var s = 0; xs.foreach(x => s += x); s }
@main def run(): Unit = println(f(List(1, 2, 3)))
""",
    "closure_this": """
class C(val k: Int) { def f(xs: List[Int]) = xs.map(x => x * k) }
@main def run(): Unit = println(C(2).f(List(1, 2)))
""",
    "closure_param": """
def f(k: Int, xs: List[Int]) = xs.filter(x => x > k)
@main def run(): Unit = println(f(1, List(1, 2, 3)))
""",
    "closure_outer_member": """
class O { val base = 10; class I { def f(xs: List[Int]) = xs.map(x => x + base) } }
@main def run(): Unit = { val o = O(); println(o.I().f(List(1))) }
""",
    "closure_local_def": """
def f(xs: List[Int]) = { def g(i: Int) = i * 2; xs.map(x => g(x) + 1) }
@main def run(): Unit = println(f(List(1, 2)))
""",
    "local_def_sibling_self": """
def f(n: Int): Int = { def even(i: Int): Boolean = if i == 0 then true else odd(i - 1); def odd(i: Int): Boolean = if i == 0 then false else even(i - 1); def fact(i: Int): Int = if i <= 1 then 1 else i * fact(i - 1); if even(n) then fact(n) else -fact(n) }
@main def run(): Unit = println(s"${f(4)} ${f(3)}")
""",
    "local_defs_three_deep": """
def f(a: Int): Int = { def g(b: Int): Int = { def h(c: Int): Int = { def k(d: Int) = a + b + c + d; k(1) }; h(2) }; g(3) }
@main def run(): Unit = println(f(4))
""",
    "local_def_in_closure": """
def f(xs: List[Int]) = xs.map { x => def twice(i: Int) = i * 2 + x; twice(x) }
@main def run(): Unit = println(f(List(1, 2)))
""",
    "closure_in_local_def": """
def f(xs: List[Int]) = { def g(k: Int) = xs.map(x => x + k); g(5) }
@main def run(): Unit = println(f(List(1, 2)))
""",
    "local_lazy_closure": """
def f(xs: List[Int]) = { lazy val k = { println("init"); 7 }; xs.map(x => x + k) }
@main def run(): Unit = println(f(List(1, 2)))
""",
    "local_class_captures": """
def f(k: Int, xs: List[Int]) = { var s = 1; val t = 2; class L(m: Int) { def g = k + s + t + m + xs.size; def this() = this(100) }; s = 3; List(L(1).g, L().g) }
@main def run(): Unit = println(f(4, List(1, 2)))
""",
    "local_class_this": """
class C(val k: Int) { def f = { class L { def g = k * 2 }; L().g } }
@main def run(): Unit = println(C(3).f)
""",
    "local_class_in_local_class": """
def f(k: Int) = { class A(a: Int) { def g = { class B(b: Int) { def h = k + a + b }; B(1).h } }; A(2).g }
@main def run(): Unit = println(f(3))
""",
    "anon_in_ctor_arg": """
trait T { def v: Int }
class Box(t: T) { def get = t.v }
class C(k: Int) extends Box(new T { def v = k + 1 })
@main def run(): Unit = println(C(4).get)
""",
    "anon_in_field": """
trait T { def v: Int }
class C(k: Int) { val t: T = new T { def v = k * 3 }; def get = t.v }
@main def run(): Unit = println(C(2).get)
""",
    "local_def_defaults": """
def f(k: Int) = { def g(a: Int = k, b: Int = 2) = a * 10 + b; g() + g(b = 5) }
@main def run(): Unit = println(f(1))
""",
    "by_name_arg": """
def twice(x: => Int) = x + x
def f(k: Int) = { var n = 0; twice { n += 1; k + n } }
@main def run(): Unit = println(f(5))
""",
    "nonlocal_return": """
def f(xs: List[Int]): Int = { xs.foreach(x => if x > 1 then return x); -1 }
@main def run(): Unit = println(s"${f(List(1, 2, 3))} ${f(Nil)}")
""",
    "local_def_in_object": """
object O { def f(k: Int) = { def g(i: Int) = i + k; List(1, 2).map(g) } }
@main def run(): Unit = println(O.f(3))
""",
    "local_def_in_trait": """
trait T { def f(k: Int) = { def g(i: Int) = i + k; List(1, 2).map(x => g(x)) } }
class C extends T
@main def run(): Unit = println(C().f(3))
""",
    "local_def_in_value_class": """
class V(val u: Int) extends AnyVal { def f(k: Int) = { def g(i: Int) = i + u + k; List(1, 2).map(g) } }
@main def run(): Unit = println(V(1).f(2))
""",
    "local_def_in_ctor": """
class C(k: Int) { def h(i: Int) = i; val r = { def g(i: Int) = h(i) + k; List(1, 2).map(g) } }
@main def run(): Unit = println(C(3).r)
""",
    "local_def_top_level": """
def top(k: Int) = { def g(i: Int) = i + k; List(1, 2).map(g) }
@main def run(): Unit = println(top(3))
""",
    "private_from_nested": """
class C { private def secret = 41; class N { def peek = secret + 1 } }
@main def run(): Unit = { val c = C(); println(c.N().peek) }
""",
    "private_from_companion": """
class C { private def secret = 7 }
object C { def peek(c: C) = c.secret * 2 }
@main def run(): Unit = println(C.peek(C()))
""",
    "private_from_closure": """
class C { private def secret = 5; def f(xs: List[Int]) = xs.map(x => x + secret) }
@main def run(): Unit = println(C().f(List(1)))
""",
    "outer_unused": """
class O { class I { def v = 1 }; def make = I() }
@main def run(): Unit = println(O().make.v)
""",
    "outer_used": """
class O(val k: Int) { class I { def v = k + 1 }; def make = I() }
@main def run(): Unit = println(O(4).make.v)
""",
    "anon_outer_unused": """
trait T { def v: Int }
class O { def make: T = new T { def v = 2 } }
@main def run(): Unit = println(O().make.v)
""",
    "lambda_in_lambda": """
def f(xs: List[Int]) = xs.flatMap(x => xs.map(y => x * y))
@main def run(): Unit = println(f(List(1, 2)))
""",
    "closure_in_object_static": """
object O { val xs = List(1, 2).map(x => x + 1) }
@main def run(): Unit = println(O.xs)
""",
}


def cells():
    out = []
    for name, text in sorted(CELLS.items()):
        out.append((name, {f"{name}.scala": f"package lm_{name}\n{text.lstrip()}"}, f"lm_{name}.run"))
    for name in ABI_FIXTURES:
        p = ABI / f"{name}.scala"
        out.append((f"abi_{name}", {p.name: p.read_text()}, None))
    return out
