object Main:
  def main(args: Array[String]): Unit =
    try
      (2: @unchecked) match { case 1 => () }
    catch case _: scala.MatchError => println(7)
