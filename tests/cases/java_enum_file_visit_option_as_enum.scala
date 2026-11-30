// A java.nio.file.FileVisitOption constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.FileVisitOption.FOLLOW_LINKS
    println("Enum parent\t" + (x eq java.nio.file.FileVisitOption.FOLLOW_LINKS))
