trait P { extension (x: Int) def f(y: Int): Int = 11 }; class C extends P { extension (x: Int) override def f(y: Int): Int = 22 }
object Main { def main(args: Array[String]): Unit = { val p: P = new C; println(p.f(0)(0)) } }
