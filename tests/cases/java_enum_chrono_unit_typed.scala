// The scala-library JavaScript platform lacks this java.time implementation.
// java.time.temporal.ChronoUnit has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.time.temporal.ChronoUnit, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.time.temporal.ChronoUnit]).compareTo(java.time.temporal.ChronoUnit.NANOS)))
    println(label + " generic\t" + (generic(v, java.time.temporal.ChronoUnit.NANOS)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.temporal.ChronoUnit.NANOS
    check("NANOS", java.time.temporal.ChronoUnit.NANOS, x)
    check("MICROS", java.time.temporal.ChronoUnit.MICROS, java.time.temporal.ChronoUnit.MICROS)
    check("MILLIS", java.time.temporal.ChronoUnit.MILLIS, java.time.temporal.ChronoUnit.MILLIS)
    check("SECONDS", java.time.temporal.ChronoUnit.SECONDS, java.time.temporal.ChronoUnit.SECONDS)
    check("MINUTES", java.time.temporal.ChronoUnit.MINUTES, java.time.temporal.ChronoUnit.MINUTES)
    check("HOURS", java.time.temporal.ChronoUnit.HOURS, java.time.temporal.ChronoUnit.HOURS)
    check("HALF_DAYS", java.time.temporal.ChronoUnit.HALF_DAYS, java.time.temporal.ChronoUnit.HALF_DAYS)
    check("DAYS", java.time.temporal.ChronoUnit.DAYS, java.time.temporal.ChronoUnit.DAYS)
    check("WEEKS", java.time.temporal.ChronoUnit.WEEKS, java.time.temporal.ChronoUnit.WEEKS)
    check("MONTHS", java.time.temporal.ChronoUnit.MONTHS, java.time.temporal.ChronoUnit.MONTHS)
    check("YEARS", java.time.temporal.ChronoUnit.YEARS, java.time.temporal.ChronoUnit.YEARS)
    check("DECADES", java.time.temporal.ChronoUnit.DECADES, java.time.temporal.ChronoUnit.DECADES)
    check("CENTURIES", java.time.temporal.ChronoUnit.CENTURIES, java.time.temporal.ChronoUnit.CENTURIES)
    check("MILLENNIA", java.time.temporal.ChronoUnit.MILLENNIA, java.time.temporal.ChronoUnit.MILLENNIA)
    check("ERAS", java.time.temporal.ChronoUnit.ERAS, java.time.temporal.ChronoUnit.ERAS)
    check("FOREVER", java.time.temporal.ChronoUnit.FOREVER, java.time.temporal.ChronoUnit.FOREVER)
