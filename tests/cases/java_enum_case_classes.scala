// Enum.compareTo accepts distinct classes with the same declaring enum.
enum C extends java.lang.Enum[C]:
  case A extends C
  case B extends C
object Main:
  def main(args: Array[String]): Unit =
    println("same runtime class\t" + (C.A.getClass == C.B.getClass))
    println("compareTo\t" + C.A.compareTo(C.B))
