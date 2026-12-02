class Outer { type T = String; trait P { def f(x: T): Int = 11 }; class C extends P { override def f(x: String): Int = 22 }; def run: Int = (new C: P).f("x") }
object Main { def main(args: Array[String]): Unit = { println(new Outer().run) } }
