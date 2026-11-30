// A java.nio.file.FileVisitResult constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.FileVisitResult.CONTINUE.getDeclaringClass == classOf[java.nio.file.FileVisitResult]))
