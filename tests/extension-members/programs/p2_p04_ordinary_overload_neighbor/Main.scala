trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  def f(x: String): Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2)(3))
