// P.compareTo returns the difference of ordinals.
enum P extends java.lang.Enum[P]:
  case A, B, C
object Main:
  def check(label: String, v: P): Unit =
    println(label + " compareTo first\t" + (v.compareTo(P.A)))
  def main(args: Array[String]): Unit =
    check("A", P.A)
    check("B", P.B)
    check("C", P.C)
