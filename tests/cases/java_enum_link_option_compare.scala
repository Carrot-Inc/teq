// java.nio.file.LinkOption.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.nio.file.LinkOption): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.nio.file.LinkOption.NOFOLLOW_LINKS)))
  def main(args: Array[String]): Unit =
    check("NOFOLLOW_LINKS", java.nio.file.LinkOption.NOFOLLOW_LINKS)
