trait A:
  extension (x: Int) def f(y: Int = 5): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int = 7): Int = x * y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)())
