package accessors.overload

trait A {
  def f(x: String): String = "string"
  def f(x: Int): String = "int"
}
trait T extends A {
  override def f(x: String): String = "T>" + super.f(x)
  override def f(x: Int): String = "T>" + super.f(x)
}
