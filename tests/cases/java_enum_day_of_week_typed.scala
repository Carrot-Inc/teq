// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.DayOfWeek has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.time.DayOfWeek, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.time.DayOfWeek]).compareTo(java.time.DayOfWeek.MONDAY)))
    println(label + " generic\t" + (generic(v, java.time.DayOfWeek.MONDAY)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.DayOfWeek.MONDAY
    check("MONDAY", java.time.DayOfWeek.MONDAY, x)
    check("TUESDAY", java.time.DayOfWeek.TUESDAY, java.time.DayOfWeek.TUESDAY)
    check("WEDNESDAY", java.time.DayOfWeek.WEDNESDAY, java.time.DayOfWeek.WEDNESDAY)
    check("THURSDAY", java.time.DayOfWeek.THURSDAY, java.time.DayOfWeek.THURSDAY)
    check("FRIDAY", java.time.DayOfWeek.FRIDAY, java.time.DayOfWeek.FRIDAY)
    check("SATURDAY", java.time.DayOfWeek.SATURDAY, java.time.DayOfWeek.SATURDAY)
    check("SUNDAY", java.time.DayOfWeek.SUNDAY, java.time.DayOfWeek.SUNDAY)
