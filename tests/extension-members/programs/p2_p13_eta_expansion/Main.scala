trait A:
  extension (x: Int) def f(y: Int): Int = 1
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x + y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    val fun: Int => Int = a.f(2)
    println(fun(3))
