// A java.nio.file.attribute.PosixFilePermission constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.attribute.PosixFilePermission.OWNER_READ.getDeclaringClass == classOf[java.nio.file.attribute.PosixFilePermission]))
