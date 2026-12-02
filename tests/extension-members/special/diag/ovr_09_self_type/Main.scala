trait A { def f(x: Int): Int = 11 }; trait B { self: A => override def f(x: Int): Int = 22 }; class C extends A with B
object Main { def main(args: Array[String]): Unit = { println((new C: A).f(0)) } }
