trait P[T] { def f(x: Array[T]): Int = 11 }; class C extends P[String] { override def f(x: Array[String]): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P[String]).f(Array("x"))) } }
