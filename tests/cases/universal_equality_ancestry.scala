// BigInt and BigDecimal inherit ScalaNumber for type tests, overloads and virtual calls.
object universal_equality_ancestry:
  def parent(n: java.lang.Number): String = "Number"
  def parent(n: scala.math.ScalaNumber): String = "ScalaNumber"

  def ancestry(label: String, a: Any): Unit =
    println(label + "/ScalaNumber " + a.isInstanceOf[scala.math.ScalaNumber])
    println(label + "/java.lang.Number " + a.isInstanceOf[java.lang.Number])
    val number = a match
      case n: java.lang.Number => "Number"
      case _ => "miss"
    println(label + "/numberMatch " + number)
    val specific = a match
      case n: scala.math.ScalaNumber => "ScalaNumber"
      case n: java.lang.Number => "Number"
      case _ => "miss"
    println(label + "/scalaFirst " + specific)
    val general = (a: @unchecked) match
      case n: java.lang.Number => "Number"
      case n: scala.math.ScalaNumber => "ScalaNumber"
      case _ => "miss"
    println(label + "/numberFirst " + general)
    val underlying = a match
      case n: scala.math.ScalaNumber => n.underlying().toString
      case _ => "miss"
    println(label + "/underlying " + underlying)

  def main(args: Array[String]): Unit =
    ancestry("BigInt", BigInt(65))
    println("BigInt/overload " + parent(BigInt(65)))
    ancestry("BigDecimal", BigDecimal(65))
    println("BigDecimal/overload " + parent(BigDecimal(65)))
    ancestry("Int", 65)
