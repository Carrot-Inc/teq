trait A:
  def f: Int = 90
  extension (x: Int) def f: Int = 10
class B extends A:
  extension (x: Int) override def f: Int = 100
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
    println(a.f)
