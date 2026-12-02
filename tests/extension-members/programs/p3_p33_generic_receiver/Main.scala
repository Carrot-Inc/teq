trait A:
  extension [T](x: T) def f(y: T): T = x
class B extends A:
  extension [T](x: T) override def f(y: T): T = y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
    println(a.f("a")("b"))
