trait P { def f[F[_]](x: F[Int]): Int = 11 }; class C extends P { override def f[G[_]](x: G[Int]): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f[List](List(0))) } }
