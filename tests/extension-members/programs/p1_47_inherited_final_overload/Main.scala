trait A:
  extension (x: Int) final def f: Int = x + 10
class B extends A:
  extension (x: String) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
