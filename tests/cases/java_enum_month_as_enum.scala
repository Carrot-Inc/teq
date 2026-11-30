// A java.time.Month constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.Month.JANUARY
    println("Enum parent\t" + (x eq java.time.Month.JANUARY))
