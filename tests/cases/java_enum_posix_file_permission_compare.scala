// java.nio.file.attribute.PosixFilePermission.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.attribute.PosixFilePermission): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.attribute.PosixFilePermission.OWNER_READ)))
  def main(args: Array[String]): Unit =
    check("OWNER_READ", java.nio.file.attribute.PosixFilePermission.OWNER_READ)
    check("OWNER_WRITE", java.nio.file.attribute.PosixFilePermission.OWNER_WRITE)
    check("OWNER_EXECUTE", java.nio.file.attribute.PosixFilePermission.OWNER_EXECUTE)
    check("GROUP_READ", java.nio.file.attribute.PosixFilePermission.GROUP_READ)
    check("GROUP_WRITE", java.nio.file.attribute.PosixFilePermission.GROUP_WRITE)
    check("GROUP_EXECUTE", java.nio.file.attribute.PosixFilePermission.GROUP_EXECUTE)
    check("OTHERS_READ", java.nio.file.attribute.PosixFilePermission.OTHERS_READ)
    check("OTHERS_WRITE", java.nio.file.attribute.PosixFilePermission.OTHERS_WRITE)
    check("OTHERS_EXECUTE", java.nio.file.attribute.PosixFilePermission.OTHERS_EXECUTE)
