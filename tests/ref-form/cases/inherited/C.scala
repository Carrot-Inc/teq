package p

class C extends Base {
  def take(v: Int): Int = v
  val rhs: Int = x
  val arg: Int = take(x)
}
