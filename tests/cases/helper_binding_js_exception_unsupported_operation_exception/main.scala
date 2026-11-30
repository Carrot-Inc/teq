object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.UnsupportedOperationException
    catch case _: lookalike.lang.UnsupportedOperationException => println(7)
