object Main { def main(args: Array[String]): Unit = { trait P[T] { def f(x: T): Int = 11 }; class C extends P[String] { override def f(x: String): Int = 22 }; println((new C: P[String]).f("x")) } }
