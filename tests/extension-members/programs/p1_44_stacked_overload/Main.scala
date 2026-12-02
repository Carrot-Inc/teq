trait A:
  extension (x: Int) def f: Int = 10
trait B extends A:
  extension (x: Int) abstract override def f: Int = super.f(x) + 20
class C extends A with B
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(3))
