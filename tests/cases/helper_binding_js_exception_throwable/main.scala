object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.Throwable
    catch case _: lookalike.lang.Throwable => println(7)
