package p

class C {
  def take(v: Int): Int = v
  def f(x: Int): Int = {
    val rhs: Int = x
    val arg: Int = take(x)
    arg
  }
}
