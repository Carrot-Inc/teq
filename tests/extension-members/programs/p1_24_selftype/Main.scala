trait A:
  extension (x: Int) def f: Int = 10
trait Use:
  self: A =>
  def call: Int = f(3)
class B extends A with Use:
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    println((new B).call)
