package p

class C extends Base {
  def take(v: Int): Int = v
  val rhs: Int = this.x
  val arg: Int = take(this.x)
}
