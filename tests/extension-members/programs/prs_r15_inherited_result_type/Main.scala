trait A:
  extension (x: Int) def f: Long = 1L
class B extends A:
  extension (x: Int) override def f = 2
object Main:
  def show(x: Long): String = "long"
  def show(x: Int): String = "int"
  def main(args: Array[String]): Unit =
    println(show((new B).f(1)))
