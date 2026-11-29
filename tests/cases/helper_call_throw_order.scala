object Main:
  def operand(name: String, fail: Boolean): Any =
    println(name)
    if fail then throw new IllegalStateException(name)
    name
  def compare(firstFails: Boolean): Unit =
    try println(operand("first", firstFails) == operand("second", true))
    catch case e: IllegalStateException => println("caught " + e.getMessage)
  def main(args: Array[String]): Unit =
    compare(false)
    compare(true)
