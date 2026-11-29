object Main:
  def main(args: Array[String]): Unit =
    println(Library.compare(7, 7L))
    println(Library.hashed())
    println(Library.pair(List(1, 2)))
    println(Library.render(StringContext("<", ">")))
    println(Library.defaulted())
    println(Macros.value)
