package probe
class A {
  def m(x: Int): String = "Aint"
  def m(x: String): String = "Astr"
}
trait T extends A {
  def both: String = super.m(1) + "," + super.m("s")
}
class B extends A with T
