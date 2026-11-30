package p

class C extends Base {
  def take(v: Int): Int = v
  val rhs: Int = m(1)
  val arg: Int = take(m(1))
}
