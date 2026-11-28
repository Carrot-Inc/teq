@main def run(): Unit =
  def choose(x: Int): Int = Patterns.choose(x)
  println(choose(0))
  println(choose(2))
