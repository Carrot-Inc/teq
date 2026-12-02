class C extends JVar { override def f(xs: String*): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: JVar = new C; println(p.f("x")); println(new C().f("x")) } }
