trait P { def f(x: Null): Int = 11; def g(x: Nothing): Int = 33 }; class C extends P { override def f(x: Null): Int = 22; override def g(x: Nothing): Int = 44 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f(null)) } }
