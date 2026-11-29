//> using platform js
// Float.toString supplies the decimal digits in decimal(Float, mc) and isDecimalFloat.
// Scala.js prints the widened value. The lean std lacks the isDecimalFloat member.
object universal_equality_float_text:
  def same(a: Any, b: Any): Boolean = a == b
  extension (a: Any) def isDecimalFloat: String = "missing"
  def compare(label: String, d: Any, kind: String, n: Any): Unit =
    println(label + "/" + kind + "/== " + same(d, n))
    println(label + "/" + kind + "/hashesAgree " + (d.## == n.##))
    println(label + "/" + kind + "/leftHash " + d.##)
    println(kind + "/" + label + "/== " + same(n, d))
    println(kind + "/" + label + "/hashesAgree " + (n.## == d.##))
    println(kind + "/" + label + "/rightHash " + d.##)
  def check(label: String, d: BigDecimal): Unit =
    println(label + "/isDecimalFloat " + d.isDecimalFloat)
  def fromFloat(label: String, d: BigDecimal): Unit =
    println(label + "/isDecimalDouble " + d.isDecimalDouble)
    check(label, d)
    compare(label, d, "MinDouble", Double.MinPositiveValue)
    compare(label, d, "D0.1", 0.1)
    compare(label, d, "D1e23", 1e23)
    compare(label, d, "F0.1", 0.1f)
  def main(args: Array[String]): Unit =
    import java.math.MathContext
    check("BD5E-324-p1", BigDecimal("5E-324", new MathContext(1)))
    check("BD4.9E-324-p1", BigDecimal("4.9E-324", new MathContext(1)))
    check("BD0.1-p1", BigDecimal("0.1", new MathContext(1)))
    check("BD1E23-p1", BigDecimal("1E23", new MathContext(1)))
    check("BD0.10000000149011612-p1", BigDecimal("0.10000000149011612", new MathContext(1)))
    fromFloat("BDdecimal(0.1f)-p1", BigDecimal.decimal(0.1f, new MathContext(1)))
    check("BD5E-324-p2", BigDecimal("5E-324", new MathContext(2)))
    check("BD4.9E-324-p2", BigDecimal("4.9E-324", new MathContext(2)))
    check("BD0.1-p2", BigDecimal("0.1", new MathContext(2)))
    check("BD1E23-p2", BigDecimal("1E23", new MathContext(2)))
    check("BD0.10000000149011612-p2", BigDecimal("0.10000000149011612", new MathContext(2)))
    fromFloat("BDdecimal(0.1f)-p2", BigDecimal.decimal(0.1f, new MathContext(2)))
    check("BD5E-324-decimal32", BigDecimal("5E-324", MathContext.DECIMAL32))
    check("BD4.9E-324-decimal32", BigDecimal("4.9E-324", MathContext.DECIMAL32))
    check("BD0.1-decimal32", BigDecimal("0.1", MathContext.DECIMAL32))
    check("BD1E23-decimal32", BigDecimal("1E23", MathContext.DECIMAL32))
    check("BD0.10000000149011612-decimal32", BigDecimal("0.10000000149011612", MathContext.DECIMAL32))
    fromFloat("BDdecimal(0.1f)-decimal32", BigDecimal.decimal(0.1f, MathContext.DECIMAL32))
    check("BD5E-324-unlimited", BigDecimal("5E-324", MathContext.UNLIMITED))
    check("BD4.9E-324-unlimited", BigDecimal("4.9E-324", MathContext.UNLIMITED))
    check("BD0.1-unlimited", BigDecimal("0.1", MathContext.UNLIMITED))
    check("BD1E23-unlimited", BigDecimal("1E23", MathContext.UNLIMITED))
    check("BD0.10000000149011612-unlimited", BigDecimal("0.10000000149011612", MathContext.UNLIMITED))
    fromFloat("BDdecimal(0.1f)-unlimited", BigDecimal.decimal(0.1f, MathContext.UNLIMITED))
