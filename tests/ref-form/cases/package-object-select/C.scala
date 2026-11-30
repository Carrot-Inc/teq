package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = p.`package`.x
  val arg: Int = take(p.`package`.x)
}
