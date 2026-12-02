trait P { def f(x: Int): Int = 11 }; class C extends P { def f(x: String): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println(Inspect.count[C]) } }
