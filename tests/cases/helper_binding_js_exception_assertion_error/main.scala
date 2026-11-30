object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.AssertionError
    catch case _: lookalike.lang.AssertionError => println(7)
