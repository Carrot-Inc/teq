object Main:
  def operand(name: String): Any = { println(name); 7 }
  def compare(): Boolean =
    operand("before") == (try operand("body") finally println("finally"))
  def main(args: Array[String]): Unit = println(compare())
