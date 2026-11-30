// A java.util.concurrent.TimeUnit constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.util.concurrent.TimeUnit.NANOSECONDS
    println("Enum parent\t" + (x eq java.util.concurrent.TimeUnit.NANOSECONDS))
