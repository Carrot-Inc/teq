trait A:
  extension (x: String) def f(y: Int): Int = x.length + y
class B extends A:
  extension (x: Int) def f(y: Int): Int = x * y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f("abc")(2))
