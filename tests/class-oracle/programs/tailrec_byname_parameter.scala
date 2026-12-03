package p18
object Main:
  @annotation.tailrec def f(n: Int, x: => Int): Int = if n == 0 then x else f(n-1, 7)
  def main(args: Array[String]): Unit = println(f(100000, 0))
