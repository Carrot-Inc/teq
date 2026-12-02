trait P { def f(x: String | java.lang.Integer): Int = 11 }; class C extends P { override def f(x: java.lang.Integer | String): Int = 22 }
object Main { def main(args: Array[String]): Unit = { println((new C: P).f("x")) } }
