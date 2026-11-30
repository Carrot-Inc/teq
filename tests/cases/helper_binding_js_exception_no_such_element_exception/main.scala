object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.util.NoSuchElementException
    catch case _: lookalike.util.NoSuchElementException => println(7)
