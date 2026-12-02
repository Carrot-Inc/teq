trait A:
  extension (x: Int) def f(y: Int): Int = x + y
  extension (x: String) def f(y: Int): Int = x.length + y
class B extends A:
  extension (x: String) override def f(y: Int): Int = 90
  extension (x: Int) override def f(y: Int): Int = x * y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
