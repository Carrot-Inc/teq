trait A:
  extension (x: Int) def f(y: Int): Int = x+y
object B extends A:
  extension (x: String) def f(y: Int): Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A = B
    println(a.f(3)(2))
