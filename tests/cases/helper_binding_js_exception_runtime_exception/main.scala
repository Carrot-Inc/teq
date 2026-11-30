object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.RuntimeException
    catch case _: lookalike.lang.RuntimeException => println(7)
