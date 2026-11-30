// java.nio.file.StandardOpenOption has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.nio.file.StandardOpenOption, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.nio.file.StandardOpenOption]).compareTo(java.nio.file.StandardOpenOption.READ)))
    println(label + " generic\t" + (generic(v, java.nio.file.StandardOpenOption.READ)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.StandardOpenOption.READ
    check("READ", java.nio.file.StandardOpenOption.READ, x)
    check("WRITE", java.nio.file.StandardOpenOption.WRITE, java.nio.file.StandardOpenOption.WRITE)
    check("APPEND", java.nio.file.StandardOpenOption.APPEND, java.nio.file.StandardOpenOption.APPEND)
    check("TRUNCATE_EXISTING", java.nio.file.StandardOpenOption.TRUNCATE_EXISTING, java.nio.file.StandardOpenOption.TRUNCATE_EXISTING)
    check("CREATE", java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.CREATE)
    check("CREATE_NEW", java.nio.file.StandardOpenOption.CREATE_NEW, java.nio.file.StandardOpenOption.CREATE_NEW)
    check("DELETE_ON_CLOSE", java.nio.file.StandardOpenOption.DELETE_ON_CLOSE, java.nio.file.StandardOpenOption.DELETE_ON_CLOSE)
    check("SPARSE", java.nio.file.StandardOpenOption.SPARSE, java.nio.file.StandardOpenOption.SPARSE)
    check("SYNC", java.nio.file.StandardOpenOption.SYNC, java.nio.file.StandardOpenOption.SYNC)
    check("DSYNC", java.nio.file.StandardOpenOption.DSYNC, java.nio.file.StandardOpenOption.DSYNC)
