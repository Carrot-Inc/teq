trait P { def f(x: Int): AnyRef }; class C extends P { override def f(x: Int) = if (x == 0) "child" else f(0) }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(1)) } }
