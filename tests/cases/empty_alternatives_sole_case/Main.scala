@main def run(): Unit =
  try println(Patterns.choose(7))
  catch case e: MatchError => println(e.getClass.getName)
