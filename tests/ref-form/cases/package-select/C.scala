package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = p.O.x
  val arg: Int = take(p.O.x)
}
