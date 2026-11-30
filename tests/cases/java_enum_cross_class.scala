// Enum.compareTo throws ClassCastException for this operand.
object Main:
  def main(args: Array[String]): Unit =
    try println("result\t" + (java.util.concurrent.TimeUnit.DAYS.asInstanceOf[Comparable[Any]].compareTo(java.time.Month.JANUARY)))
    catch case _: ClassCastException => println("result\tClassCastException")
