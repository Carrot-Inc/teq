class B:
  def g(x: Int): Int = x + 1
  def callG: Int = g(1)
object Main:
  def main(args: Array[String]): Unit =
    println(new C().callG)
