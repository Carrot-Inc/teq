package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = O.x
  val arg: Int = take(O.x)
}
