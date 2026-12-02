class A:
  extension (x: Int) private def f: Int = 10
  def call: Int = f(3)
class B extends A:
  extension (x: Int) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    println((new B).call)
