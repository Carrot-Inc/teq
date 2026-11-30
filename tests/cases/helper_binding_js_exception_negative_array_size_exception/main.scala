object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.NegativeArraySizeException
    catch case _: lookalike.lang.NegativeArraySizeException => println(7)
