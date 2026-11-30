object Main { def f(x: String, y: String): Boolean = x < y; def main(args: Array[String]): Unit = { try { println(f(null, "a")) } catch { case _: NullPointerException => println("null failed") } } }
