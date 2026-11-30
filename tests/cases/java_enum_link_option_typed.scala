// java.nio.file.LinkOption has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.nio.file.LinkOption, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.nio.file.LinkOption]).compareTo(java.nio.file.LinkOption.NOFOLLOW_LINKS)))
    println(label + " generic\t" + (generic(v, java.nio.file.LinkOption.NOFOLLOW_LINKS)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.LinkOption.NOFOLLOW_LINKS
    check("NOFOLLOW_LINKS", java.nio.file.LinkOption.NOFOLLOW_LINKS, x)
