trait A[T]:
  extension (x: T) def f(y: T): T = x
class B extends A[Int]:
  extension (x: Int) override def f(y: Int): Int = y
object Main:
  def main(args: Array[String]): Unit =
    val a: A[Int] = new B
    println(a.f(3)(2))
