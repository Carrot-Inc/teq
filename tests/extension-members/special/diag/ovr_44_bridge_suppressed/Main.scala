trait P[A] { def f(x: A): Int = 11 }; trait Q[A] extends P[A] { def f(x: A & String): Int = 22 }; object C extends Q[Int]
object Main { def main(args: Array[String]): Unit = { println(C.f(42)); println((C: P[Int]).f(42)) } }
