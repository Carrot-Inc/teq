
object Main:
  def main(args: Array[String]): Unit =
    class Local:
      extension (x: Int) def f: Int = x+8
    println(new Local().f(2))
