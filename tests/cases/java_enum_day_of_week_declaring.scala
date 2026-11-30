// A java.time.DayOfWeek constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.time.DayOfWeek.MONDAY.getDeclaringClass == classOf[java.time.DayOfWeek]))
