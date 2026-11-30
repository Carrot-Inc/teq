// A java.time.temporal.ChronoUnit constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.time.temporal.ChronoUnit.NANOS.getDeclaringClass == classOf[java.time.temporal.ChronoUnit]))
