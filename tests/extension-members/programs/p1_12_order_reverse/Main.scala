trait A:
  extension (x: Int) def f: Int = 10
  extension (x: String) def f: Int = 20
class B extends A:
  extension (x: String) override def f: Int = 200
  extension (x: Int) override def f: Int = 100
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
    println(a.f("hi"))
