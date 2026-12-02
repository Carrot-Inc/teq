trait P { def f(x: Int = 11): Int = x }; trait Q extends P { abstract override def f(x: Int): Int = super.f(x) + 1 }; class C extends P with Q
object Main { def main(args: Array[String]): Unit = { println(new C().f()) } }
