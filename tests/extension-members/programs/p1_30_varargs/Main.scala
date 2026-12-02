trait A:
  extension (x: Int) def f(y: Int*): Int = 10
class B extends A:
  extension (x: Int) override def f(y: Int*): Int = y.size + x
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(4,5))
