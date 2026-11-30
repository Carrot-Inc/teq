trait Root { type T; trait Base { def f(x: T): String; def f(x: Boolean): String = "boolean" } }
class Outer extends Root { type T = String
  class L1 {
    class C extends Base { override def f(x: String): String = "string"; def f(x: Int): String = "integer" }
    def apply(): String = { val b: Base = new C; b.f("x") }
  }
  def apply(): String = new L1().apply()
}
@main def run(): Unit = println(new Outer().apply())
