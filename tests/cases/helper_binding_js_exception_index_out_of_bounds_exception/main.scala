object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.IndexOutOfBoundsException
    catch case _: lookalike.lang.IndexOutOfBoundsException => println(7)
