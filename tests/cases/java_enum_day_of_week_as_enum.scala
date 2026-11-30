// A java.time.DayOfWeek constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.DayOfWeek.MONDAY
    println("Enum parent\t" + (x eq java.time.DayOfWeek.MONDAY))
