package p
import O.{x as y}
class C {
  def take(v: Int): Int = v
  val rhs: Int = y
  val arg: Int = take(y)
}
