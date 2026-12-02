trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    val fn: Int => Int = a.f(3)
    println(fn(4))
