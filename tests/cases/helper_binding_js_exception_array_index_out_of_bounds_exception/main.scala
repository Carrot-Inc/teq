object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.ArrayIndexOutOfBoundsException
    catch case _: lookalike.lang.ArrayIndexOutOfBoundsException => println(7)
