// BoxesRunTime compares by the wider boxed kind and dispatches to ScalaNumber.equals.
// JavaScript represents Char as String and shares a number representation across boxed kinds.
object universal_equality_objects:
  final class OwnNumber extends java.lang.Number:
    override def intValue(): Int = 65
    override def longValue(): Long = 65L
    override def floatValue(): Float = 65.0f
    override def doubleValue(): Double = 65.0
    override def equals(other: Any): Boolean = other match
      case _: Int | _: Char | _: BigInt | _: OwnNumber => true
      case _ => false
    override def hashCode(): Int = 65

  def same(a: Any, b: Any): Boolean = a == b
  def show(label: String, a: Any, b: Any): Unit =
    println(label + " " + same(a, b) + " " + (a.## == b.##) + " " + a.## + " " + b.##)

  def compareAll(label: String, a: Any): Unit =
    show(label + "/Byte", a, (65: Byte))
    show(label + "/Short", a, (65: Short))
    show(label + "/Char", a, 'A')
    show(label + "/Int", a, 65)
    show(label + "/Long", a, 65L)
    show(label + "/Float", a, 65.0f)
    show(label + "/Double", a, 65.0)
    show(label + "/BigInt", a, BigInt(65))
    show(label + "/BigDecimal", a, BigDecimal(65))
    show(label + "/Number", a, new OwnNumber)
    show(label + "/String", a, "A")
    show(label + "/Null", a, null)
  def main(args: Array[String]): Unit =
    compareAll("BigInt", BigInt(65))
    compareAll("BigDecimal", BigDecimal(65))
    compareAll("Number", new OwnNumber)
    compareAll("String", "A")
    compareAll("Null", null)
