// java.nio.file.attribute.PosixFilePermission has the same state through Enum, Comparable and an F-bound.
object Main:
  def generic[T <: java.lang.Enum[T]](a: T, b: T): String =
    a.name() + "," + a.ordinal() + "," + a.compareTo(b) + "," + (a.hashCode() == System.identityHashCode(a))
  def check(label: String, v: java.nio.file.attribute.PosixFilePermission, e: java.lang.Enum[?]): Unit =
    println(label + " Enum name\t" + (e.name()))
    println(label + " Enum ordinal\t" + (e.ordinal()))
    println(label + " Enum toString\t" + (e.toString))
    println(label + " Enum hashCode==identity\t" + (e.hashCode() == System.identityHashCode(v)))
    println(label + " Enum equals self\t" + (e.equals(v)))
    println(label + " Comparable compareTo first\t" + ((v: Comparable[java.nio.file.attribute.PosixFilePermission]).compareTo(java.nio.file.attribute.PosixFilePermission.OWNER_READ)))
    println(label + " generic\t" + (generic(v, java.nio.file.attribute.PosixFilePermission.OWNER_READ)))
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.attribute.PosixFilePermission.OWNER_READ
    check("OWNER_READ", java.nio.file.attribute.PosixFilePermission.OWNER_READ, x)
    check("OWNER_WRITE", java.nio.file.attribute.PosixFilePermission.OWNER_WRITE, java.nio.file.attribute.PosixFilePermission.OWNER_WRITE)
    check("OWNER_EXECUTE", java.nio.file.attribute.PosixFilePermission.OWNER_EXECUTE, java.nio.file.attribute.PosixFilePermission.OWNER_EXECUTE)
    check("GROUP_READ", java.nio.file.attribute.PosixFilePermission.GROUP_READ, java.nio.file.attribute.PosixFilePermission.GROUP_READ)
    check("GROUP_WRITE", java.nio.file.attribute.PosixFilePermission.GROUP_WRITE, java.nio.file.attribute.PosixFilePermission.GROUP_WRITE)
    check("GROUP_EXECUTE", java.nio.file.attribute.PosixFilePermission.GROUP_EXECUTE, java.nio.file.attribute.PosixFilePermission.GROUP_EXECUTE)
    check("OTHERS_READ", java.nio.file.attribute.PosixFilePermission.OTHERS_READ, java.nio.file.attribute.PosixFilePermission.OTHERS_READ)
    check("OTHERS_WRITE", java.nio.file.attribute.PosixFilePermission.OTHERS_WRITE, java.nio.file.attribute.PosixFilePermission.OTHERS_WRITE)
    check("OTHERS_EXECUTE", java.nio.file.attribute.PosixFilePermission.OTHERS_EXECUTE, java.nio.file.attribute.PosixFilePermission.OTHERS_EXECUTE)
