object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.IllegalArgumentException
    catch case _: lookalike.lang.IllegalArgumentException => println(7)
