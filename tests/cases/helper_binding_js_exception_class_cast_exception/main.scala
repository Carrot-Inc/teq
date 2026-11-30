object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.ClassCastException
    catch case _: lookalike.lang.ClassCastException => println(7)
