// A java.util.stream.Collector.Characteristics constant may be assigned to Enum[?].
object Main:
  def main(args: Array[String]): Unit =
    val x: java.lang.Enum[?] = java.util.stream.Collector.Characteristics.CONCURRENT
    println("Enum parent\t" + (x eq java.util.stream.Collector.Characteristics.CONCURRENT))
