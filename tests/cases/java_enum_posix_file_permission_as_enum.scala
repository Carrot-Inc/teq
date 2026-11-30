// A java.nio.file.attribute.PosixFilePermission constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.attribute.PosixFilePermission.OWNER_READ
    println("Enum parent\t" + (x eq java.nio.file.attribute.PosixFilePermission.OWNER_READ))
