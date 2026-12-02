trait A:
  extension [T](x: List[T]) def f: Int = 10
class B extends A:
  extension (x: Int) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(List(2)))
