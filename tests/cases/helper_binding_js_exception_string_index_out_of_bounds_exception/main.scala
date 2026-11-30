object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.StringIndexOutOfBoundsException
    catch case _: lookalike.lang.StringIndexOutOfBoundsException => println(7)
