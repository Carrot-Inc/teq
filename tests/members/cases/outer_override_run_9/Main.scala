trait Root { type T; trait Base { def f(x: T): String; def f(x: Boolean): String = "boolean" } }
class Outer extends Root { type T = String
  class L1 {
  class L2 {
  class L3 {
  class L4 {
  class L5 {
  class L6 {
  class L7 {
  class L8 {
  class L9 {
    class C extends Base { override def f(x: String): String = "string"; def f(x: Int): String = "integer" }
    def apply(): String = { val b: Base = new C; b.f("x") }
  }
  def apply(): String = new L9().apply()
  }
  def apply(): String = new L8().apply()
  }
  def apply(): String = new L7().apply()
  }
  def apply(): String = new L6().apply()
  }
  def apply(): String = new L5().apply()
  }
  def apply(): String = new L4().apply()
  }
  def apply(): String = new L3().apply()
  }
  def apply(): String = new L2().apply()
  }
  def apply(): String = new L1().apply()
}
@main def run(): Unit = println(new Outer().apply())
