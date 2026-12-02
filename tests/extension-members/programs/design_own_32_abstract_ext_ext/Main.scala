trait A:
  extension (x: Int) def f: Int
class C extends A:
  extension (x: Int) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    println((new C: A).f(1))
