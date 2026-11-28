@main def run(): Unit =
  var calls = 0
  def next(): Int =
    calls += 1
    calls
  println(Patterns.choose(next()))
  println(calls)
