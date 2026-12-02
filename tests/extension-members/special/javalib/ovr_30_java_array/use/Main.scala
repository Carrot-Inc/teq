class C extends JArray[String] { override def f(xs: Array[String]): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: JArray[String] = new C; println(p.f(Array("x"))) } }
