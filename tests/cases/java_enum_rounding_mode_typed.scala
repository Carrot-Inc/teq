// java.math.RoundingMode has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.math.RoundingMode, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.math.RoundingMode]).compareTo(java.math.RoundingMode.UP)))
    println(label + " generic\t" + (generic(v, java.math.RoundingMode.UP)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.math.RoundingMode.UP
    check("UP", java.math.RoundingMode.UP, x)
    check("DOWN", java.math.RoundingMode.DOWN, java.math.RoundingMode.DOWN)
    check("CEILING", java.math.RoundingMode.CEILING, java.math.RoundingMode.CEILING)
    check("FLOOR", java.math.RoundingMode.FLOOR, java.math.RoundingMode.FLOOR)
    check("HALF_UP", java.math.RoundingMode.HALF_UP, java.math.RoundingMode.HALF_UP)
    check("HALF_DOWN", java.math.RoundingMode.HALF_DOWN, java.math.RoundingMode.HALF_DOWN)
    check("HALF_EVEN", java.math.RoundingMode.HALF_EVEN, java.math.RoundingMode.HALF_EVEN)
    check("UNNECESSARY", java.math.RoundingMode.UNNECESSARY, java.math.RoundingMode.UNNECESSARY)
