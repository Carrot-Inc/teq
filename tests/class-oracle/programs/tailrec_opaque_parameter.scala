package p16
object Main:
  opaque type N = Int
  @annotation.tailrec def f(n: Int, x: N): N = if n == 0 then x else f(n-1, x+1)
  def main(args: Array[String]): Unit = println(f(100000, 0))
