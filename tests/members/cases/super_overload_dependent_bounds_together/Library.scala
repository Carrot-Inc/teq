package grid_bound_prefix
class A
class B
trait Z
trait Holder[X, Y] { type P <: X; type Q <: Y }
trait Parent {
  val h: Holder[A, B]
  def f(x: h.P): String = "left"
  def f(x: h.Q): String = "right"
}
trait Calls extends Parent {
  def both: String = super.f(null.asInstanceOf[h.P]) + "," + super.f(null.asInstanceOf[h.Q])
}
