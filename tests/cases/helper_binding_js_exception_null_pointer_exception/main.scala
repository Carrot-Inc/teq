object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.NullPointerException
    catch case _: lookalike.lang.NullPointerException => println(7)
