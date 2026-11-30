// A java.nio.file.LinkOption constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.LinkOption.NOFOLLOW_LINKS.getDeclaringClass == classOf[java.nio.file.LinkOption]))
