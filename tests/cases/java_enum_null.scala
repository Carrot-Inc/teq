// Enum.compareTo throws NullPointerException for this operand.
object Main:
  def main(args: Array[String]): Unit =
    try println("result\t" + (java.util.concurrent.TimeUnit.DAYS.compareTo(null)))
    catch case _: NullPointerException => println("result\tNullPointerException")
