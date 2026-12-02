trait A:
  def f(x: Int): Int = 1
abstract class B extends A:
  override def f(x: Int): Int
class C extends B:
  override def f(x: Int): Int = 3
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(1))
