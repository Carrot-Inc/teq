// A java.nio.file.StandardCopyOption constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.StandardCopyOption.REPLACE_EXISTING
    println("Enum parent\t" + (x eq java.nio.file.StandardCopyOption.REPLACE_EXISTING))
