trait A:
  extension (x: Int) def f: Int
class C extends A:
  def f(x: Int): Int = 12
object Main:
  def main(args: Array[String]): Unit =
    println(1)
