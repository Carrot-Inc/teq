// A P constant reports its declaring enum.
enum P extends java.lang.Enum[P]:
  case A, B, C
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (P.A.getDeclaringClass == classOf[P]))
