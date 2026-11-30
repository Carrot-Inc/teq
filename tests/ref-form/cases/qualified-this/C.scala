package p

class C extends Base {
  def take(v: Int): Int = v
  val rhs: Int = C.this.x
  val arg: Int = take(C.this.x)
}
