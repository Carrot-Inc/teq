class P { def f(x: Int): Int = 11 }; class C extends P { private def f(x: Int): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(0)) } }
