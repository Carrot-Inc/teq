// P has the same state through Enum, Comparable and an F-bound.
enum P extends java.lang.Enum[P]:
  case A, B, C
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: P, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[P]).compareTo(P.A)))
    println(label + " generic\t" + (generic(v, P.A)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = P.A
    check("A", P.A, x)
    check("B", P.B, P.B)
    check("C", P.C, P.C)
