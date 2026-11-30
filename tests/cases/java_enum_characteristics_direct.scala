// java.util.stream.Collector.Characteristics constants read directly and through Any, including their identity hash.
object Main:
  def check(label: String, v: java.util.stream.Collector.Characteristics): Unit =
    println(label + " name\t" + (v.name()))
    println(label + " ordinal\t" + (v.ordinal()))
    println(label + " toString\t" + (v.toString))
    println(label + " equals self\t" + (v.equals(v)))
    println(label + " equals first\t" + (v.equals(java.util.stream.Collector.Characteristics.CONCURRENT)))
    println(label + " == first\t" + (v == java.util.stream.Collector.Characteristics.CONCURRENT))
    println(label + " hashCode==identity\t" + (v.hashCode() == System.identityHashCode(v)))
    println(label + " ##==hashCode\t" + (v.## == v.hashCode()))
    println(label + " valueOf eq\t" + (java.util.stream.Collector.Characteristics.valueOf(label) eq v))
    println(label + " match first\t" + (v match { case java.util.stream.Collector.Characteristics.CONCURRENT => "first"; case _ => "other" }))
    println(label + " Any toString\t" + ((v: Any).toString))
    println(label + " Any ==\t" + ((v: Any) == (v: Any)))
    println(label + " Any hashCode==identity\t" + ((v: Any).hashCode == System.identityHashCode(v)))
  def main(args: Array[String]): Unit =
    println("values\t" + java.util.stream.Collector.Characteristics.values().map(_.name()).mkString(","))
    check("CONCURRENT", java.util.stream.Collector.Characteristics.CONCURRENT)
    check("UNORDERED", java.util.stream.Collector.Characteristics.UNORDERED)
    check("IDENTITY_FINISH", java.util.stream.Collector.Characteristics.IDENTITY_FINISH)
