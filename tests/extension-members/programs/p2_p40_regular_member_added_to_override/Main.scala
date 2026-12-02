trait A:
  extension (x: Int) def f: Int = x+10
class B extends A:
  def f: Int = 99
  extension (x: Int) override def f: Int = x+20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2))
