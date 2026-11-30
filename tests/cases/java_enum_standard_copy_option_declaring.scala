// A java.nio.file.StandardCopyOption constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.StandardCopyOption.REPLACE_EXISTING.getDeclaringClass == classOf[java.nio.file.StandardCopyOption]))
