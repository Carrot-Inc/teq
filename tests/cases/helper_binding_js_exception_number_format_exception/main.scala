object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.NumberFormatException
    catch case _: lookalike.lang.NumberFormatException => println(7)
