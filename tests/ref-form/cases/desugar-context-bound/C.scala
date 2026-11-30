package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = O.g(1)
  val arg: Int = take(O.g(1))
}
