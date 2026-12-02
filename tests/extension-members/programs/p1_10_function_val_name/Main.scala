trait A:
  extension (x: Int) def f: Int = x + 10
class B extends A:
  val f: Int => Int = x => x + 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
