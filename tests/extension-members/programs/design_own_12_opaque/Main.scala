object O:
  opaque type N = Int
  def n: N = 3
  class C:
    extension (x: N) def f: Int = x+10
object Main:
  def main(args: Array[String]): Unit =
    println(new O.C().f(O.n))
