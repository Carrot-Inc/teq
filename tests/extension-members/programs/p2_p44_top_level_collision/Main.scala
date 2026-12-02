extension (x: A) def f: Int = 12
class A:
  extension (x: Int) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    println((new A).f)
