// A java.time.Month constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.time.Month.JANUARY.getDeclaringClass == classOf[java.time.Month]))
