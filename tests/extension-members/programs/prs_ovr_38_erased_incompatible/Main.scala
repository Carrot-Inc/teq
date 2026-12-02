trait P { def f(x: List[Int]): Int = 11 }; class C extends P { def f(x: List[String]): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(Nil)) } }
