class C extends JRaw { override def f(xs: java.util.List[?]): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: JRaw = new C; println(p.f(null)) } }
