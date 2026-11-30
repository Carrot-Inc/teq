// An override written without a result type takes the overridden member's result before its body is typed, so a
// recursive call in the body (through an overload or itself) reads it (Namer.inferredResultType 2256-2269).
class A { def m(x: Int = 4): Int = x }
class B extends A { override def m(x: Int) = m("abc") + x; def m(s: String) = s.length }

abstract class G[T] { def m(x: Int): T }
class GB extends G[Int] { override def m(x: Int) = if x > 0 then m(x - 1) + 1 else 0 }

abstract class W { def m(x: Int): AnyVal }
class WB extends W { override def m(x: Int) = if x > 0 then m(x - 1) else 7 }

trait T { def m(x: Int): Long }

@main def run(): Unit = {
  println(new B().m(3))
  println(new B().m("abc"))
  println(new B().m())
  val g: G[Int] = new GB
  println(g.m(5))
  val w: AnyVal = new WB().m(2)
  println(w)
  val t = new T { override def m(x: Int) = if x > 0 then m(x - 1) * 2 else 1L }
  println(t.m(4))
}
