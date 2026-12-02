trait A[T]:
  extension (x: T) def f: Int = 10
class B extends A[Int]:
  extension (x: String) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A[Int] = new B
    println(a.f(2))
