object Main:
  def operand(label: String, value: Int): Any = { println(label); value }
  def compare(): Boolean =
    (operand("a", 1) == operand("b", 1)) == (operand("c", 2) == operand("d", 3))
  def boxed(): Boolean =
    ((operand("a", 1) == operand("b", 1)): Any) == ((operand("c", 2) == operand("d", 3)): Any)
  def main(args: Array[String]): Unit =
    println(compare())
    println(boxed())
