// A user-defined ScalaNumber supplies equals against an Int or Char in either order.
// On JavaScript a Char on the left is a string.
object universal_equality_scala_number:
  final class OwnScalaNumber extends scala.math.ScalaNumber:
    override def underlying(): AnyRef = this
    override def isWhole(): Boolean = true
    override def intValue(): Int = 65
    override def longValue(): Long = 65L
    override def floatValue(): Float = 65.0f
    override def doubleValue(): Double = 65.0
    override def equals(other: Any): Boolean = other match
      case _: Int | _: Char => true
      case _ => false
    override def hashCode(): Int = 65

  def same(a: Any, b: Any): Boolean = a == b
  def show(label: String, a: Any, b: Any): Unit =
    println(label + " " + same(a, b) + " " + (a.## == b.##) + " " + a.## + " " + b.##)

  def main(args: Array[String]): Unit =
    show("OwnScalaNumber/Int", new OwnScalaNumber, 65)
    show("Int/OwnScalaNumber", 65, new OwnScalaNumber)
    show("OwnScalaNumber/Char", new OwnScalaNumber, 'A')
    show("Char/OwnScalaNumber", 'A', new OwnScalaNumber)
