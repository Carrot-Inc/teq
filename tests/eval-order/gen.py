"""Generate the evaluation-order cells and their source inventory."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from textwrap import indent

ROOT = Path(__file__).resolve().parent
SHAPES = {}


def cell(name, family, rung, body, state='"-"'):
    if name in SHAPES:
        raise ValueError(f"duplicate cell {name}")
    SHAPES[name] = family, rung, body.strip(), state


cell("byname", "application", "L1", """
def f(a: Int,b: => Int,c: Int): Unit = { e("body", 0); println(a+b+b+c) }
def exercise(): Unit = f(c=e("c",3),b=e("b",2),a=e("a",1))
""")

cell("captured", "assignment", "L1", """
var result = 0
def exercise(): Unit = {
  var x = 1
  val f = () => { x += e("value", 2); println(x) }
  f()
  f()
  result = x
}
""", "result.toString")

cell("constructor", "application", "L1", """
class C(a:Int,b:Int) { e("constructor", 0); println(a+b) }
def exercise(): Unit={ new C(b=e("b",2),a=e("a",1)); () }
""")

cell("conversionop", "assignment", "L1", """
import scala.language.implicitConversions
class C { var x=1 }; val c=new C
class W(val c:C) { def p:Int = { e("get", 0); c.x }; def p_=(v:Int): Unit = { e("set", 0); c.x=v } }
given Conversion[C,W] with { def apply(c:C): W = { e("convert", 0); new W(c) } }
def r(): C = { e("receiver", 0); c }
def exercise(): Unit = { r().p += e("value",2); println(c.x) }
""", "c.x.toString")

cell("defaults", "application", "L1", """
def f(a: Int)(b: Int=e("default",a+1)): Unit = println(a+b)
def exercise(): Unit = f(e("a",2))()
""")

cell("etabyname", "eta", "L2", """
def f(a: => Int):Int=a+a
def exercise(): Unit={ val g=f; e("ready", 0); println(g(e("arg",2))) }
""")

cell("etaclauses", "eta", "L1", """
def f(a:Int)(b:Int):Int = { e("body", 0); a+b }
def exercise(): Unit = { val g: Int=>Int=f(e("early",1)); e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("etadefaults", "eta", "L2", """
def f(a:Int=e("default",1)):Int=a+1
def exercise(): Unit={ val g:Int=>Int=f; e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("etaextension", "eta", "L1", """
class C(val n:Int)
extension(c:C) def m(x:Int):Int=c.n+x
def mk():C={ e("make", 0); new C(2) }
def exercise(): Unit={ val g:Int=>Int=mk().m; e("ready", 0); println(g(2)); println(g(4)) }
""")

cell("etaoverload", "eta", "L1", """
class C { def m(x:Int):Int=x+1; def m(x:String):String=x+"!" }
def mk():C={ e("make", 0); new C }
def exercise(): Unit={ val g:Int=>Int=mk().m; e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("etareceiver", "eta", "L1", """
class C { def m(x:Int):Int = x+1 }
def mk():C = { e("make", 0); new C }
def exercise(): Unit = { val g:Int=>Int=mk().m; e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("etaunderscore", "eta", "L1", """
def f(a:Int)(b:Int):Int = { e("body", 0); a+b }
def exercise(): Unit = { val g=f(e("early",1)) _; e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("etausing", "eta", "L2", """
given Int = e("given",5)
def f(a:Int)(using b:Int):Int={ e("body", 0); a+b }
def exercise(): Unit={ val g:Int=>Int=f; e("ready", 0); println(g(2)); println(g(3)) }
""")

cell("extensionop", "assignment", "L1", """
class C { var x=1 }; val c=new C
extension (c:C) { def p:Int = { e("get", 0); c.x }; def p_=(v:Int): Unit = { e("set", 0); c.x=v } }
def r(): C = { e("receiver", 0); c }
def exercise(): Unit = { r().p += e("value",2); println(c.x) }
""", "c.x.toString")

cell("fieldop", "assignment", "L1", """
class C { var x=1 }; val c=new C
def r(): C = { e("receiver", 0); c }
def exercise(): Unit = { r().x += e("value",2); println(c.x) }
""", "c.x.toString")

cell("forclauses", "application", "L1", """
def exercise(): Unit={ val xs=for { a <- List(e("source",1)); b <- List(e("inner",2)) if e("guard",1)==1 } yield e("yield",a+b); println(xs.sum) }
""")

cell("functionnamed", "application", "L1", """
object K { e("K init", 0) }
val f: (a: Int,b: K.type) => Int = (a,b) => a
def exercise(): Unit = println(f(b=K,a=e("n",1)))
""")

cell("dependentkeys", "application", "dependent-result", """
trait Key { type V; val value:V }
def key():Key={ e("key", 0); new Key { type V=Int; val value=1 } }
def get(k:Key):k.V=k.value
def use(k:Key)(v:k.V):Unit=e("use", 0)
def exercise(): Unit=use(key())(get(key()))
""")

cell("indexed", "assignment", "L1", """
class A { var x=1; def apply(i:Int): Int = { e("get", 0); x }; def update(i:Int,v:Int): Unit = { e("set", 0); x=v } }
val a=new A
def exercise(): Unit = { a(e("index",0)) += e("value",2); println(a.x) }
""", "a.x.toString")

cell("inlinenamed", "application", "L1", """
inline def f(a:Int,b:Int):Int=a+a+b
def exercise(): Unit=println(f(b=e("b",2),a=e("a",1)))
""")

cell("javaeta", "eta", "L1", """
def mk():java.lang.StringBuilder={ e("make", 0); new java.lang.StringBuilder("abc") }
def exercise(): Unit={ val g:Int=>Char=mk().charAt; e("ready", 0); println(g(0)); println(g(1)) }
""")

cell("javavarargs", "application", "L2", """
def exercise(): Unit={ val g=java.util.Arrays.asList[String]; e("ready", 0); println(g({ e("a", 0); "a" },{ e("b", 0); "b" }).size()) }
""")

cell("named", "application", "L1", """
def f(a: Int, b: Int): Unit = println(a+b)
def exercise(): Unit = f(b=e("b",2),a=e("a",1))
""")

cell("nullary", "application", "L2", """
def f():Int=e("body",1)
def exercise(): Unit=println(f)
""")

cell("parent", "application", "L1", """
class P(a:Int,b:Int) { e("parent", 0); println(a+b) }
class C extends P(b=e("b",2),a=e("a",1)) { e("child", 0) }
def exercise(): Unit={ new C; () }
""")

cell("pattern", "application", "L1", """
def rhs():(Int,Int)={ e("rhs", 0); (1,2) }
def exercise(): Unit={ val (a,b)=rhs(); println(a+b) }
""")

cell("property", "assignment", "L1", """
class C { var x=1; def p: Int = { e("get", 0); x }; def p_=(v:Int): Unit = { e("set", 0); x=v } }
val o=new C
def exercise(): Unit = { o.p += e("value",1); println(o.x) }
""", "o.x.toString")

cell("purecase", "receiver", "L1", """
case class C(x:Int)
object C { e("companion", 0); var n=0 }
def f(a:Int,b:C):Unit=println(a+b.x)
def exercise(): Unit=f(b=C(1),a=e("a",2))
""")

cell("pureval", "receiver", "L1", """
class C { e("constructor", 0) }
val c=new C
lazy val lazyC={ e("lazy", 0); new C }
def f(a:Int,b:C):Unit=e("body", 0)
def exercise(): Unit={ f(b=c,a=e("a",1)); f(b=lazyC,a=e("b",2)) }
""")

cell("receivernamed", "receiver", "L1", """
class C { def f(a:Int,b:Int): Unit = println(a+b) }
def r(): C = { e("receiver", 0); new C }
def exercise(): Unit = r().f(b=e("b",2),a=e("a",1))
""")

cell("rightassoc", "application", "L1", """
class B { def +=:(v:Int): Unit = { e("op", 0); () } }
def buf(): B = { e("buffer", 0); new B }
def exercise(): Unit = { e("value",1) +=: buf() }
""")

cell("splice", "application", "L1", """
def f(a: Int)(xs: Int*): Unit = println(a+xs.sum)
def xs(): Seq[Int] = { e("xs", 0); Seq(2,3) }
def exercise(): Unit = f(e("a",1))(xs()*)
""")

cell("update", "assignment", "L1", """
class A { def update(i:Int,v:Int): Unit = e("update", 0) }
class C { def y:A = { e("y", 0); new A } }
def x():C = { e("x", 0); new C }
def exercise(): Unit = x().y(e("index",0)) = e("value",2)
""")

cell("valapply", "application", "L1", """
class C { def apply(a:Int,b:Int): Unit = println(a+b) }
val f = { e("val", 0); new C }
def exercise(): Unit = f(b=e("b",2),a=e("a",1))
""")

cell("includedextension", "eta", "L1", """
class Ops:
  extension (x: Int) def twice: Int = x * 2
def make(): Ops =
  e("make", 0)
  new Ops
def exercise(): Unit =
  val f: Int => Int = make().twice
  e("ready", 0)
  println(f(2))
  println(f(3))
""")

cell("enumvalueof", "adaptation", "L2", """
enum E:
  case A
def make(): E.type =
  e("make", 0)
  E
def exercise(): Unit =
  val f: String => E = make().valueOf
  println(f("A"))
""")

cell("equalityvalue", "adaptation", "L2", """
def exercise(): Unit =
  val f = "x".==
  println(f("x"))
""")

cell("localtostring", "adaptation", "L2", """
def exercise(): Unit =
  def toString(): String = "local"
  val x: String = toString
  println(x)
""")

cell("defaultarity", "adaptation", "L2", """
def exercise(): Unit =
  def f(a: Int, b: Int = 2): Int = a + b
  val g: Int => Int = f
  println(g(1))
""")

cell("companionval", "adaptation", "L2", """
case class Box(n: Int)
object Stock:
  e("stock-init", 0)
  val alias: Box.type = Box
def exercise(): Unit =
  println(Stock.alias(3).n)
""")

cell("inlinereceiver", "receiver", "L1", """
class Ops:
  def m(y: Int): Int = y * 2
inline def mkI(): Ops = { e("mkI", 0); new Ops }
def exercise(): Unit =
  val g: Int => Int = mkI().m
  e("ready", 0)
  println(g(2))
  println(g(3))
""")

cell("valuereceiver", "receiver", "L1", """
class V(val x: Int) extends AnyVal:
  def f(a: Int, b: Int): Int = x + a * 10 + b * 100
def mkV(): V = { e("mkV", 0); V(1) }
def exercise(): Unit =
  println(mkV().f(b = { e("b", 0); 2 }, a = { e("a", 0); 3 }))
""")

cell("intoperator", "adaptation", "L2", """
def exercise(): Unit = {
  val f: Int => Int = e("receiver", 3).+
  println(f(e("value", 5)))
}
""")

for name, init in [("objectreceiver", ""), ("initreceiver", 'e("init", 0); ')]:
    cell(name, "receiver", "L1", f"""
object Ops {{ {init}def f(a: Int, b: Int): Int = a + b }}
def exercise(): Unit = println(Ops.f(b = e("b", 2), a = e("a", 1)))
""")

cell("newreceiver", "eta", "L1", """
class C { def id(i: Int): C = this }
def exercise(): Unit = {
  val f: Int => C = (new C).id
  e("ready", 0)
  println(f(1) eq f(2))
}
""")

cell("companiontouch", "application", "L1", """
case class C(x: Int, y: Int)
object C { e("companion", 0) }
def exercise(): Unit = println(C(y = e("y", 2), x = e("x", 1)))
""")

cell("structural", "application", "L1", """
class R extends Selectable {
  def applyDynamic(name: String)(args: Any*): Any =
    args(0).asInstanceOf[Int] + args(1).asInstanceOf[Int]
}
object K { val value = e("init", 2) }
def exercise(): Unit = {
  val r = new R().asInstanceOf[R { def f(a: Int, b: Int): Int }]
  println(r.f(a = e("a", 1), b = K.value))
}
""")

cell("inlineparam", "liftargs", "L1", """
inline def f(inline a: Int, b: Int): Int = a + a + b
def exercise(): Unit = println(f(b = e("b", 2), a = e("a", 1)))
""")
cell("repeatednamed", "liftargs", "L1", """
def f(a: Int, xs: Int*): Int = a + xs.sum
def exercise(): Unit = println(f(xs = e("x", 2), a = e("a", 1)))
""")
cell("dollarparam", "liftargs", "L1", """
def f(a$b: Int, c: Int): Int = a$b + c
def exercise(): Unit = println(f(c = e("c", 2), a$b = e("a", 1)))
""")

for name, args in [("inorder", 'a = e("a", 1), b = e("b", 2)'), ("posargs", 'e("a", 1), e("b", 2)')]:
    cell(name, "bytes", "L1", f"""
def f(a: Int, b: Int): Unit = println(a + b)
def exercise(): Unit = f({args})
""")

ASSIGN = """
class C { var x = 0 }
val first = new C
val second = new C
var current = first
def receiver(): C = { e("receiver", 0); current }
"""
for name, value in [
    ("orderplain", 'e("value", 7)'),
    ("orderthrow", '{ e("value", 0); throw new IllegalArgumentException("value") }'),
    ("orderstate", '{ current = second; e("value", 7) }'),
]:
    cell(name, "assignment", "X1", ASSIGN + f"""
def value(): Int = {value}
def exercise(): Unit = receiver().x = value()
""", '"first=" + first.x + ",second=" + second.x')

cell("ordervaluefield", "assignment", "X1", """
class Box(var n: Int)
class V(val b: Box) extends AnyVal
val box = Box(0)
def receiver(): V = { e("receiver", 0); V(box) }
def exercise(): Unit = receiver().b.n = e("value", 5)
""", "box.n.toString")

cell("ordernested", "assignment", "X1", """
class Inner { var x = 0 }
class Outer { val in = new Inner }
val outer = new Outer
def receiver(): Outer = { e("receiver", 0); outer }
def exercise(): Unit = receiver().in.x = e("value", 3)
""", "outer.in.x.toString")

cell("ordersetter", "assignment", "X1", """
class C {
  var n = 0
  def x: Int = n
  def x_=(v: Int): Unit = { e("setter", 0); n = v }
}
val c = new C
def receiver(): C = { e("receiver", 0); c }
def exercise(): Unit = receiver().x = e("value", 7)
""", "c.n.toString")

parameters = ", ".join(f"p{i}: Int" for i in range(255))
arguments = ", ".join(["1"] * 255)
cell("localarity", "application", "L1", f"""
def test(): Int = {{
  def f({parameters}): Int = p0
  println(f({arguments}))
  0
}}
def exercise(): Unit = println(test())
""")

RENDER = """
var n = 0
class C { override def toString: String = { e("render", 0); n.toString } }
def a(): C = { e("a", 0); new C }
def b(): String = { e("b", 0); n = 1; "b" }
"""
chain = '"" + a() + b()'
for name, definitions, expr in [
    ("literal", "", 's"${a()}${b()}"'),
    ("explicit", "", 'StringContext("", "", "").s(a(), b())'),
    ("explicitreceiver", 'def context(): StringContext = { e("receiver", 0); StringContext("", "", "") }',
     'context().s(a(), b())'),
    ("custom", """
extension (sc: StringContext)
  def custom(xs: Any*): String = { e("interpolate", 0); sc.s(xs*) }
""", 'custom"${a()}${b()}"'),
    ("rawtext", "", 'raw"${a()}${b()}"'),
    ("explicitraw", "", 'StringContext("", "", "").raw(a(), b())'),
    ("formatted", "", 'f"${a()}%s${b()}%s"'),
    ("objecttext", 'object B { val text = initialize() }\ndef b(): String = B.text', 's"${a()}${B.text}"'),
]:
    operands = RENDER
    if name == "objecttext":
        operands = RENDER.replace("def b(): String", "def initialize(): String")
    for suffix, expression in [("", expr), ("control", chain)]:
        cell(name + suffix, "interpolation", "I1",
             operands + definitions + f"\ndef exercise(): Unit = println({expression})", "n.toString")

cell("blockchain", "concatenation", "I1", RENDER + """
def exercise(): Unit = println("" + a() + { var i = 0; while i < 1 do { n = 1; i += 1 }; "b" } + "c")
""", "n.toString")
cell("longchain", "concatenation", "I1", RENDER + """
def piece(): String = ""
def exercise(): Unit = println("" + a() + """ + " + ".join(["piece()"] * 198 + ["b()"]) + ")", "n.toString")

for name, expr in [
    ("twice", 'java.lang.Integer.rotateLeft(ARG, 1)'),
    ("unused", 'System.getProperty("eval.order." + ARG, "absent")'),
    ("reordered", '"abc".lastIndexOf(e("character", 97), ARG)'),
    ("afterthrow", 'receiver().drop(ARG)'),
]:
    for suffix, arg in [("call", 'e("argument", 2)'), ("object", "K.value")]:
        definitions = 'object K { val value = e("init", 2) }\n' if suffix == "object" else ""
        call = "println(" + expr.replace("ARG", arg) + ")"
        if name == "afterthrow":
            # A null receiver's exception names the platform: held to the throw and the events before it.
            definitions += 'def receiver(): String = { e("receiver", 0); null }\n'
            call = "try " + call + ' catch case _: Throwable => println("threw")'
        cell(name + suffix, "template", "L1", definitions + "def exercise(): Unit = " + call)


HELPER = """object Main {
  private var number = 0
  private var events = List.empty[String]

  def e(label: String, v: Int): Int = {
    number += 1
    events = label :: events
    println(number.toString + ":" + label)
    v
  }

  def done(state: String): Unit = {
    var counts = ""
    var seen = List.empty[String]
    var remaining = events.reverse
    while remaining.nonEmpty do {
      val label = remaining.head
      if !seen.contains(label) then {
        if counts != "" then counts += ","
        counts += label + "=" + events.count(_ == label)
        seen = label :: seen
      }
      remaining = remaining.tail
    }
    println("counts: " + counts + "; state: " + state)
  }

  def main(args: Array[String]): Unit = {
    try Subject.exercise()
    catch case t: Throwable =>
      println("threw " + t.getClass.getName + ": " + t.getMessage + " after " + number)
    done(Subject.finalState)
  }
}
"""


def sources():
    for name, (family, rung, body, state) in sorted(SHAPES.items()):
        subject = indent(body, "  ") + "\n  def finalState: String = " + state + "\n"
        yield name, family, rung, f"package {name}\n\n{HELPER}\nobject Subject {{\n  import Main.e\n{subject}}}\n"


def main():
    manifest = []
    families = Counter()
    for name, family, rung, source in sources():
        directory = ROOT / "cells" / name
        directory.mkdir(parents=True, exist_ok=True)
        data = source.encode()
        (directory / "Main.scala").write_bytes(data)
        manifest.append(f"{name}\t{family}\t{rung}\t{sha256(data).hexdigest()}\n")
        families[family] += 1
    (ROOT / "manifest.tsv").write_text("".join(manifest))
    print(f"{len(manifest)} cells: " + ", ".join(f"{k} {v}" for k, v in sorted(families.items())))


if __name__ == "__main__":
    main()
