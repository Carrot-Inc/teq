object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.regex.PatternSyntaxException
    catch case _: lookalike.regex.PatternSyntaxException => println(7)
