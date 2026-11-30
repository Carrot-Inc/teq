// A java.nio.file.FileVisitOption constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.FileVisitOption.FOLLOW_LINKS.getDeclaringClass == classOf[java.nio.file.FileVisitOption]))
