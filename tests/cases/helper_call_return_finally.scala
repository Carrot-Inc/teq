object Main:
  def operand(name: String): Any = { println(name); 7 }
  def leaving(stop: Boolean): Boolean =
    operand("left") == (if stop then
      println("return")
      return false
    else operand("right"))
  def cleaning(): Boolean =
    (try operand("body") finally println("finally")) == operand("after")
  def main(args: Array[String]): Unit =
    println(leaving(true))
    println(leaving(false))
    println(cleaning())
