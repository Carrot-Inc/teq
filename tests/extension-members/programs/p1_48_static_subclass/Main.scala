trait A:
  extension (x: Int) def f: Int = x + 10
class B extends A:
  extension (x: String) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val b = new B
    println(b.f(3))
    println(b.f("hi"))
