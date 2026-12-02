trait A:
  extension (x: Int) def f(y: Int = 5): Int = x + y
class B extends A:
  extension (x: String) def f(y: Int = 8): Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)())
