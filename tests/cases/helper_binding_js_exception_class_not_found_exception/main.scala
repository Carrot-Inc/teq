object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.lang.ClassNotFoundException
    catch case _: lookalike.lang.ClassNotFoundException => println(7)
