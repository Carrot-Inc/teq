trait A:
  extension (x: Int) def f(y: Int = 5): Int = x + y
trait B extends A
class C extends B
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(3)())
