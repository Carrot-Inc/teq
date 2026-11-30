// java.nio.file.StandardCopyOption.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.StandardCopyOption): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.StandardCopyOption.REPLACE_EXISTING)))
  def main(args: Array[String]): Unit =
    check("REPLACE_EXISTING", java.nio.file.StandardCopyOption.REPLACE_EXISTING)
    check("COPY_ATTRIBUTES", java.nio.file.StandardCopyOption.COPY_ATTRIBUTES)
    check("ATOMIC_MOVE", java.nio.file.StandardCopyOption.ATOMIC_MOVE)
