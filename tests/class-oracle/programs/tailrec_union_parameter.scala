package p17
object Main:
  @annotation.tailrec def f(n: Int, x: String | Int): String | Int = if n == 0 then x else f(n-1, x)
  def main(args: Array[String]): Unit = println(f(100000, "ok"))
