// A constant with a case-specific method still reports its declaring enum.
trait Body:
  override def toString: String = "body"
enum C extends java.lang.Enum[C]:
  case A extends C
  case B extends C, Body
object Main:
  def main(args: Array[String]): Unit =
    println("case body\t" + C.B.toString)
    println("declaring class\t" + (C.B.getDeclaringClass == classOf[C]))
