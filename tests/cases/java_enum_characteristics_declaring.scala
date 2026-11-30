// A java.util.stream.Collector.Characteristics constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.util.stream.Collector.Characteristics.CONCURRENT.getDeclaringClass == classOf[java.util.stream.Collector.Characteristics]))
