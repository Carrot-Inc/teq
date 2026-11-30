class AnyRef { def x: Int = 1 }; object Main { def f(using x: AnyRef): Int = hashCode(); def main(args: Array[String]): Unit = println("ok") }
