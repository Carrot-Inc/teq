trait A:
  extension (x: Int) def f(y: Int = 2): Int = x+y
class B extends A:
  extension (x: String) def f(y: Int = 7): Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)())
