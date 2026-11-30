// A java.math.RoundingMode constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.math.RoundingMode.UP
    println("Enum parent\t" + (x eq java.math.RoundingMode.UP))
