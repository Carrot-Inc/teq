trait A:
  extension [T](x: T) def f(y: Int): Int = y+10
class B extends A:
  extension (x: String) def f(y: String): Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
