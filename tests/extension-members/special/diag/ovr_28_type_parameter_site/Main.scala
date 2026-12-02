trait P[T] { def f(x: T): Int = 11 }; class C[T] extends P[T] { override def f(x: T): Int = 22 }; def invoke[T](p: P[T], x: T): Int = p.f(x)
object Main { def main(args: Array[String]): Unit = { println(invoke(new C[String], "x")) } }
