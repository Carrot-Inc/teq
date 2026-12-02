trait A:
  extension (x: Int) def f(ys: Int*): Int = 1
class B extends A:
  extension (x: Int) override def f(ys: Int*): Int = x + ys.sum
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2)())
    println(a.f(2)(3,4))
