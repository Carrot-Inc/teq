trait A:
  def f(x: Int)(y: Int = 2): Int = x+y
class B extends A:
  override def f(x: Int)(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)())
