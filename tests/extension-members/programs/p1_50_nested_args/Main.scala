trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) def f(y: Int)(z: Int): Int = x + y + z
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(4))
