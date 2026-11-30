class DummyImplicit { def x: Int = 1 }; object Main { def f(using x: DummyImplicit): Int = hashCode(); def main(args: Array[String]): Unit = println("ok") }
