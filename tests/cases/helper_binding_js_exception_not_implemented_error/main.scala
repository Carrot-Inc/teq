object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.scala.NotImplementedError
    catch case _: lookalike.scala.NotImplementedError => println(7)
