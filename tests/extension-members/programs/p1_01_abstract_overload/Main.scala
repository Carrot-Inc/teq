trait A:
  extension (x: Int) def f: Int
  extension (x: String) def f: Int
class B extends A:
  extension (x: String) def f: Int = 20
  extension (x: Int) def f: Int = 10
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
    println(a.f("hi"))
