trait A:
  def f(x: Int): Int
class C extends A:
  extension (x: Int) def f: Int = 12
object Main:
  def main(args: Array[String]): Unit =
    println(1)
