object Main:
  def main(args: Array[String]): Unit =
    println(Library.defaulted())
    println(new Box().b)
    println(Macros.value)
    println(other())

  def other(): Int = Macros.value
