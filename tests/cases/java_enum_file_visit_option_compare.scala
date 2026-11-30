// java.nio.file.FileVisitOption.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.FileVisitOption): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.FileVisitOption.FOLLOW_LINKS)))
  def main(args: Array[String]): Unit =
    check("FOLLOW_LINKS", java.nio.file.FileVisitOption.FOLLOW_LINKS)
