package p19
object Main:
  @annotation.tailrec def f(n: Int, x: Int ?=> Int): Int = if n == 0 then x(using 4) else f(n-1, x)
  def main(args: Array[String]): Unit = println(f(100000, summon[Int] + 1))
