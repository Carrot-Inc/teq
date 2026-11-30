package rowpkg.scala
class ContextFunction1:
  def n: Int = 7
object Main:
  def main(args: Array[String]): Unit =
    val x = new ContextFunction1
    println(x.n)
