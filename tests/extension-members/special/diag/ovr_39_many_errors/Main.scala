trait P { final def guard: Int = 1; def f(x: Int): Int = 11; def g(x: String): Int = 33 }; class C extends P { override def guard: Int = 2; override def f(x: Int): String = "x"; override def g(x: Int): Int = 44 }
object Main { def main(args: Array[String]): Unit = { println(1) } }
