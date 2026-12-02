trait P[T] { def f(x: T): T }; class C extends P[String] { override def f(x: String): String = "child" }
object Main { def main(args: Array[String]): Unit = { val p: P[String] = new C; println(p.f("parent")); println(new C().f("parent")) } }
