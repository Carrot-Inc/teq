trait A:
  def f(x: Int): Long = 1L
class B extends A:
  override def f(x: Int) = 2
object Main:
  def show(x: Long): String = "long"
  def show(x: Int): String = "int"
  def main(args: Array[String]): Unit =
    println(show((new B).f(1)))
