trait P { type T; def f(x: T): Int }; class C extends P { type T = String; override def f(x: String): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: P { type T = String } = new C; println(p.f("x")) } }
