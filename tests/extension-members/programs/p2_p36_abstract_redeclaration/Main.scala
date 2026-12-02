trait A:
  extension (x: Int) def f: Int = 10
trait B extends A:
  extension (x: Int) override def f: Int
class C extends B:
  extension (x: Int) override def f: Int = 30
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(2))
