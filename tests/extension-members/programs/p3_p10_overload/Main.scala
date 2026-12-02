trait A:
  extension (x: Int) final def f(y: Int): Int = x + y
class B extends A:
  extension (x: String) def f(y: Int): Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
