trait A { def f(x: Int): Int }; trait B { def f(x: Int): Int = 22 }; class C extends A with B
object Main { def main(args: Array[String]): Unit = { val c = new C; println((c: A).f(0)); println((c: B).f(0)) } }
