trait A:
  extension (x: Int) protected def f: Int = 10
  def go: Int = 2.f
class B extends A:
  extension (x: Int) override protected def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    println((new B).go)
