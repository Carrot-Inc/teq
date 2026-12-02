trait A[T]:
  extension (x: T) def f: Int = 10
class B extends A[Int]:
  extension (x: Int) override def f: Int = 20
type Alias = A[Int]
object Main:
  def main(args: Array[String]): Unit =
    val a: Alias = new B
    println(a.f(3))
