trait A:
  extension (x: Int) def f: Int = 10
class B extends A:
  override def f(x: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
