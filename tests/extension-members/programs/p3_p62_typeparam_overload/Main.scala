trait A[T]:
  extension (x: T) def f: Int = 13
class B extends A[Int]:
  extension (x: String) def f: Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A[Int] = new B
    println(a.f(3))
