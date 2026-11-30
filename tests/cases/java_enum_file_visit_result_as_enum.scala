// A java.nio.file.FileVisitResult constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.nio.file.FileVisitResult.CONTINUE
    println("Enum parent\t" + (x eq java.nio.file.FileVisitResult.CONTINUE))
