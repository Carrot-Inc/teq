trait A:
  def f(x: Int): Int = 10
trait B:
  def f(x: String): Int = 20
class C extends A with B
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(3))
    val b: B = new C
    println(b.f("hi"))
