// java.util.stream.Collector.Characteristics.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.util.stream.Collector.Characteristics): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.util.stream.Collector.Characteristics.CONCURRENT)))
  def main(args: Array[String]): Unit =
    check("CONCURRENT", java.util.stream.Collector.Characteristics.CONCURRENT)
    check("UNORDERED", java.util.stream.Collector.Characteristics.UNORDERED)
    check("IDENTITY_FINISH", java.util.stream.Collector.Characteristics.IDENTITY_FINISH)
