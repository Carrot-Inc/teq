// A java.nio.file.StandardOpenOption constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.nio.file.StandardOpenOption.READ.getDeclaringClass == classOf[java.nio.file.StandardOpenOption]))
