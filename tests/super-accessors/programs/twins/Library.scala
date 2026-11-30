package accessors.twins

class Base {
  def f(x: Int): String = "Base.int"
  def f(x: String): String = "Base.string"
}
trait Calls extends Base {
  def both: String = super.f(1) + "," + super.f("x")
}
