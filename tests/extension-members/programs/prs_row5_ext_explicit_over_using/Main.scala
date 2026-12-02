trait A:
  extension (x: Int) def f(using y: Int): Int = 10
class B extends A:
  extension (x: Int) override def f(y: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    given Int = 3
    println(a.f(2))
