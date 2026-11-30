package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = pf(1)
  val arg: Int = take(pf(1))
}
