trait A:
  def f(x: Int)(using y: Int): Int = 10
class B extends A:
  override def f(x: Int)(y: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    given Int = 3
    println(a.f(2))
