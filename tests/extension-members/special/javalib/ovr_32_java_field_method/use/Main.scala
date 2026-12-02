class C extends JBoth { override def f(): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: JBoth = new C; println(p.f()); println(p.f) } }
