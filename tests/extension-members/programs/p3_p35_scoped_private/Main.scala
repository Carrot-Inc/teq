package test
trait A:
  extension (x: Int) private[test] def f(y: Int): Int = x+y
class B extends A:
  extension (x: Int) override private[test] def f(y: Int): Int = x*y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
