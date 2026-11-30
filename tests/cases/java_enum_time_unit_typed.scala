// java.util.concurrent.TimeUnit has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.util.concurrent.TimeUnit, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.util.concurrent.TimeUnit]).compareTo(java.util.concurrent.TimeUnit.NANOSECONDS)))
    println(label + " generic\t" + (generic(v, java.util.concurrent.TimeUnit.NANOSECONDS)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.util.concurrent.TimeUnit.NANOSECONDS
    check("NANOSECONDS", java.util.concurrent.TimeUnit.NANOSECONDS, x)
    check("MICROSECONDS", java.util.concurrent.TimeUnit.MICROSECONDS, java.util.concurrent.TimeUnit.MICROSECONDS)
    check("MILLISECONDS", java.util.concurrent.TimeUnit.MILLISECONDS, java.util.concurrent.TimeUnit.MILLISECONDS)
    check("SECONDS", java.util.concurrent.TimeUnit.SECONDS, java.util.concurrent.TimeUnit.SECONDS)
    check("MINUTES", java.util.concurrent.TimeUnit.MINUTES, java.util.concurrent.TimeUnit.MINUTES)
    check("HOURS", java.util.concurrent.TimeUnit.HOURS, java.util.concurrent.TimeUnit.HOURS)
    check("DAYS", java.util.concurrent.TimeUnit.DAYS, java.util.concurrent.TimeUnit.DAYS)
