trait A; trait B; trait P { def f(x: A & B): Int = 11 }; class C extends P { override def f(x: B & A): Int = 22 }; class X extends A with B
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(new X)) } }
