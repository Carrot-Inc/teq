package p

class C {
  def take(v: Int): Int = v
  def f(start: A): Int = {
    val a: A = start
    val rhs: Int = a.b.c
    val arg: Int = take(a.b.c)
    arg
  }
}
