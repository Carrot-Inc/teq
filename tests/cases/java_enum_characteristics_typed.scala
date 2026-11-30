// java.util.stream.Collector.Characteristics has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.util.stream.Collector.Characteristics, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.util.stream.Collector.Characteristics]).compareTo(java.util.stream.Collector.Characteristics.CONCURRENT)))
    println(label + " generic\t" + (generic(v, java.util.stream.Collector.Characteristics.CONCURRENT)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.util.stream.Collector.Characteristics.CONCURRENT
    check("CONCURRENT", java.util.stream.Collector.Characteristics.CONCURRENT, x)
    check("UNORDERED", java.util.stream.Collector.Characteristics.UNORDERED, java.util.stream.Collector.Characteristics.UNORDERED)
    check("IDENTITY_FINISH", java.util.stream.Collector.Characteristics.IDENTITY_FINISH, java.util.stream.Collector.Characteristics.IDENTITY_FINISH)
