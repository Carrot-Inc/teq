trait A { def f(x: String): Int = x.length }; class B extends A { def f(x: Int): Int = hashCode() }; object Main { def main(args: Array[String]): Unit = println("ok") }
