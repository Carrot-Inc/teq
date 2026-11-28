@main def run(): Unit =
  def first(x: Any): Int = Patterns.first(x)
  def last(x: Any): Int = Patterns.last(x)
  println(first("string"))
  println(first(2))
  println(last("string"))
  println(last(2))
