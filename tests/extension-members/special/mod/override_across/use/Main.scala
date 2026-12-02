import lib.A
class B extends A:
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2))
