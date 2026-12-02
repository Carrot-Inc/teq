trait P { def f(x: Int): Int = 11 }; class C extends P { override def f(x: Int): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println(Inspect.has[P,C]) } }
