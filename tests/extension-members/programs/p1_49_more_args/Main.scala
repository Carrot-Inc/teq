trait A:
  extension (x: Int) def f: Int = x + 10
class B extends A:
  extension (x: Int) def f(y: Int): Int = x + y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
