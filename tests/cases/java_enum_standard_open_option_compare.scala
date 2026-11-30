// java.nio.file.StandardOpenOption.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.StandardOpenOption): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.StandardOpenOption.READ)))
  def main(args: Array[String]): Unit =
    check("READ", java.nio.file.StandardOpenOption.READ)
    check("WRITE", java.nio.file.StandardOpenOption.WRITE)
    check("APPEND", java.nio.file.StandardOpenOption.APPEND)
    check("TRUNCATE_EXISTING", java.nio.file.StandardOpenOption.TRUNCATE_EXISTING)
    check("CREATE", java.nio.file.StandardOpenOption.CREATE)
    check("CREATE_NEW", java.nio.file.StandardOpenOption.CREATE_NEW)
    check("DELETE_ON_CLOSE", java.nio.file.StandardOpenOption.DELETE_ON_CLOSE)
    check("SPARSE", java.nio.file.StandardOpenOption.SPARSE)
    check("SYNC", java.nio.file.StandardOpenOption.SYNC)
    check("DSYNC", java.nio.file.StandardOpenOption.DSYNC)
