trait A:
  extension (x: Int) def f: Int = 10
class B extends A:
  extension (x: String) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    val b = new B
    println(a.f(2))
    println(b.f("s"))
