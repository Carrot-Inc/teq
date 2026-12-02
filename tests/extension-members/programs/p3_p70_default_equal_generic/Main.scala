trait A[T]:
  extension (x: T) def f(y: Int = 2): Int = y+10
class B extends A[Int]:
  extension (x: Int) override def f(y: Int): Int = y+10
object Main:
  def main(args: Array[String]): Unit =
    val a: A[Int] = new B
    println(a.f(3)())
