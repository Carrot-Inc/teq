trait A[T]:
  extension (x: T) def f: Int
class B extends A[Int]:
  extension (x: Int) def f: Int = x + 1
object Main:
  def main(args: Array[String]): Unit =
    val a: A[Int] = new B
    println(a.f(1))
