trait A:
  extension (x: Int) def f: Int = x + 10
class B extends A:
  extension (x: String) def f: Int = x.length + 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2))
