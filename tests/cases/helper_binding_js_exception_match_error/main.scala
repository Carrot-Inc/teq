object Main:
  def main(args: Array[String]): Unit =
    try throw new lookalike.scala.MatchError
    catch case _: lookalike.scala.MatchError => println(7)
