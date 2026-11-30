// A java.util.concurrent.TimeUnit constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.util.concurrent.TimeUnit.NANOSECONDS.getDeclaringClass == classOf[java.util.concurrent.TimeUnit]))
