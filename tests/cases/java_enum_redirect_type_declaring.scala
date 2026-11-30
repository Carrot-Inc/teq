// A java.lang.ProcessBuilder.Redirect.Type constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.lang.ProcessBuilder.Redirect.Type.PIPE.getDeclaringClass == classOf[java.lang.ProcessBuilder.Redirect.Type]))
