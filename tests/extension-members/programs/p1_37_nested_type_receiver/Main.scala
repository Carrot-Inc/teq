trait A:
  type T
  extension (x: T) def f: Int = 10
class B extends A:
  type T = Int
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a = new B
    println(a.f(3))
