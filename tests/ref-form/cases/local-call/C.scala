package p

class C {
  def take(v: Int): Int = v
  def f(): Int = {
    def x(): Int = 1
    val rhs: Int = x()
    val arg: Int = take(x())
    arg
  }
}
