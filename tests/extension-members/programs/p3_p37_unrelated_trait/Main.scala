trait A:
  extension (x: Int) def f(y: Int): Int = x+y
trait Other:
  extension (x: String) def f(y: Int): Int = 90
class B extends A with Other
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
