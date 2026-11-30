package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = p.O.f(1)
  val arg: Int = take(p.O.f(1))
}
