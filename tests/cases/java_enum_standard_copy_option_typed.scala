// java.nio.file.StandardCopyOption has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.nio.file.StandardCopyOption, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.nio.file.StandardCopyOption]).compareTo(java.nio.file.StandardCopyOption.REPLACE_EXISTING)))
    println(label + " generic\t" + (generic(v, java.nio.file.StandardCopyOption.REPLACE_EXISTING)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.StandardCopyOption.REPLACE_EXISTING
    check("REPLACE_EXISTING", java.nio.file.StandardCopyOption.REPLACE_EXISTING, x)
    check("COPY_ATTRIBUTES", java.nio.file.StandardCopyOption.COPY_ATTRIBUTES, java.nio.file.StandardCopyOption.COPY_ATTRIBUTES)
    check("ATOMIC_MOVE", java.nio.file.StandardCopyOption.ATOMIC_MOVE, java.nio.file.StandardCopyOption.ATOMIC_MOVE)
