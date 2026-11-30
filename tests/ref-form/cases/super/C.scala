package p

class C extends Base {
  def take(v: Int): Int = v
  val rhs: Int = super.x
  val arg: Int = take(super.x)
}
