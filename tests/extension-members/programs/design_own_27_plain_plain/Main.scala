trait A:
  def f(x: Int): Int = 10
class C extends A:
  override def f(x: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    println((new C: A).f(1))
