trait A:
  extension (x: Int) def f: Int => Int = y => x+y
class B extends A:
  extension (x: Int) override def f: Int => Int = y => x*y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
