trait A:
  extension (x: Int) protected def f(y: Int): Int = x+y
  def run: Int = 3.f(2)
class B extends A:
  extension (x: Int) override protected def f(y: Int): Int = x*y
object Main:
  def main(args: Array[String]): Unit =
    println(new B().run)
