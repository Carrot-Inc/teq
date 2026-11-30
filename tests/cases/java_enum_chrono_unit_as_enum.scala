// A java.time.temporal.ChronoUnit constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.time.temporal.ChronoUnit.NANOS
    println("Enum parent\t" + (x eq java.time.temporal.ChronoUnit.NANOS))
