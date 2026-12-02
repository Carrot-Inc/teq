trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y

object Main:
  def main(args: Array[String]): Unit =
    val a: A = null
    try println(a.f(3)(2))
    catch case _: NullPointerException => println("null")
