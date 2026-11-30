// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.Month has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.time.Month, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.time.Month]).compareTo(java.time.Month.JANUARY)))
    println(label + " generic\t" + (generic(v, java.time.Month.JANUARY)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.Month.JANUARY
    check("JANUARY", java.time.Month.JANUARY, x)
    check("FEBRUARY", java.time.Month.FEBRUARY, java.time.Month.FEBRUARY)
    check("MARCH", java.time.Month.MARCH, java.time.Month.MARCH)
    check("APRIL", java.time.Month.APRIL, java.time.Month.APRIL)
    check("MAY", java.time.Month.MAY, java.time.Month.MAY)
    check("JUNE", java.time.Month.JUNE, java.time.Month.JUNE)
    check("JULY", java.time.Month.JULY, java.time.Month.JULY)
    check("AUGUST", java.time.Month.AUGUST, java.time.Month.AUGUST)
    check("SEPTEMBER", java.time.Month.SEPTEMBER, java.time.Month.SEPTEMBER)
    check("OCTOBER", java.time.Month.OCTOBER, java.time.Month.OCTOBER)
    check("NOVEMBER", java.time.Month.NOVEMBER, java.time.Month.NOVEMBER)
    check("DECEMBER", java.time.Month.DECEMBER, java.time.Month.DECEMBER)
