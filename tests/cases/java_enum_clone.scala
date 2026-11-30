// Enum.clone throws CloneNotSupportedException for this operand.
enum Q extends java.lang.Enum[Q]:
  case A
  def copyConstant(): AnyRef = super.clone()
object Main:
  def main(args: Array[String]): Unit =
    try println("result\t" + (Q.A.copyConstant()))
    catch case _: CloneNotSupportedException => println("result\tCloneNotSupportedException")
