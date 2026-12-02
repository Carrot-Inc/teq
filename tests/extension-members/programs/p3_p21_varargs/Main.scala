trait A:
  extension (x: Int) def f(ys: Int*): Int = x + ys.sum
class B extends A:
  extension (x: Int) override def f(ys: Int*): Int = x * ys.sum
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2, 4))
    println(a.f(3)())
