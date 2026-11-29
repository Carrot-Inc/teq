final class Token(val number: Int):
  override def equals(other: Any): Boolean =
    println("Token.equals")
    other match
      case t: Token => number == t.number
      case _ => false

object Main:
  def operand(label: String, value: Any): Any = { println(label); value }
  def compare(a: Any, b: Any): Unit =
    println(operand("left", a) == operand("right", b))
  def main(args: Array[String]): Unit =
    compare(65, 65L)
    compare('A', 65)
    compare(null, new Token(0))
    compare(new Token(1), new Token(1))
