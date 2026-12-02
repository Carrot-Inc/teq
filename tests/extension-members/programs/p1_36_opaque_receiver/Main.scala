object O:
  opaque type N = Int
  def n: N = 3
  trait A:
    extension (x: N) def f: Int = x + 10
  class B extends A:
    extension (x: String) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: O.A = new O.B
    println(a.f(O.n))
