final class A:
  def f(x: String): Int = 90
  extension (x: Int) def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    val a = new A
    println(a.f(3)(2))
