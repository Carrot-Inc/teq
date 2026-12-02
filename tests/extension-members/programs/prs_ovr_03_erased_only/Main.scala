trait A { def f(x: List[Int]): Int = 11 }; trait B { def f(x: List[String]): Int = 22 }; class C extends A with B
object Main { def main(args: Array[String]): Unit = { println((new C: A).f(Nil)); println((new C: B).f(Nil)) } }
