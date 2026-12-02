class A:
  extension (x: Int) private def f: Int = x + 10
  def go: Int = 2.f
class B extends A:
  extension (x: Int) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    println((new B).go)
