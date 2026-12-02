trait A:
  def f(x: Int): Int = 1
class B extends A:
  inline def f(x: String): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    println((new B).f(1))
    println((new B).f("s"))
