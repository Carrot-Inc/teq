trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
type Alias = A

object Main:
  def main(args: Array[String]): Unit =
    val a: Alias = new B
    println(a.f(3)(2))
