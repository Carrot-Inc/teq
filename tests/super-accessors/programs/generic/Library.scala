package accessors.generic

class Parent[A] {
  def f(a: A): String = "Parent"
}
trait Calls[A] extends Parent[A] {
  override def f(a: A): String = "Calls>" + super.f(a)
}
class Mid extends Parent[String] {
  override def f(a: String): String = "Mid"
}
