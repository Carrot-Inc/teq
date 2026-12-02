trait A:
  extension (x: Int) def f: Int
class B extends A:
  def f(x: Int): Int = x + 10
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
