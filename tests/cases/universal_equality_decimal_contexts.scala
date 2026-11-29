// BigDecimal.equals and isDecimalDouble convert in the default MathContext.
// The boxed primitive's own hash is independent of the decimal's construction.
object universal_equality_decimal_contexts:
  def same(a: Any, b: Any): Boolean = a == b
  def show(label: String, a: Any, b: Any): Unit =
    println(label + " " + same(a, b) + " " + (a.## == b.##) + " " + a.## + " " + b.##)

  def primitiveHash(label: String, kind: String, n: Any): Unit =
    println(label + "/" + kind + "/rightHash " + n.##)
    println(kind + "/" + label + "/leftHash " + n.##)
  def check(label: String, d: BigDecimal): Unit =
    println(label + "/isDecimalDouble " + d.isDecimalDouble)
    show(label + "/MinDouble", d, Double.MinPositiveValue)
    show("MinDouble/" + label, Double.MinPositiveValue, d)
    show(label + "/D0.1", d, 0.1)
    show("D0.1/" + label, 0.1, d)
    show(label + "/D1e23", d, 1e23)
    show("D1e23/" + label, 1e23, d)
    show(label + "/F0.1", d, 0.1f)
    show("F0.1/" + label, 0.1f, d)
  def fromFloat(label: String): Unit =
    primitiveHash(label, "MinDouble", Double.MinPositiveValue)
    primitiveHash(label, "D0.1", 0.1)
    primitiveHash(label, "D1e23", 1e23)
    primitiveHash(label, "F0.1", 0.1f)
  def main(args: Array[String]): Unit =
    import java.math.MathContext
    check("BD5E-324-p1", BigDecimal("5E-324", new MathContext(1)))
    check("BD4.9E-324-p1", BigDecimal("4.9E-324", new MathContext(1)))
    check("BD0.1-p1", BigDecimal("0.1", new MathContext(1)))
    check("BD1E23-p1", BigDecimal("1E23", new MathContext(1)))
    check("BD0.10000000149011612-p1", BigDecimal("0.10000000149011612", new MathContext(1)))
    fromFloat("BDdecimal(0.1f)-p1")
    check("BD5E-324-p2", BigDecimal("5E-324", new MathContext(2)))
    check("BD4.9E-324-p2", BigDecimal("4.9E-324", new MathContext(2)))
    check("BD0.1-p2", BigDecimal("0.1", new MathContext(2)))
    check("BD1E23-p2", BigDecimal("1E23", new MathContext(2)))
    check("BD0.10000000149011612-p2", BigDecimal("0.10000000149011612", new MathContext(2)))
    fromFloat("BDdecimal(0.1f)-p2")
    check("BD5E-324-decimal32", BigDecimal("5E-324", MathContext.DECIMAL32))
    check("BD4.9E-324-decimal32", BigDecimal("4.9E-324", MathContext.DECIMAL32))
    check("BD0.1-decimal32", BigDecimal("0.1", MathContext.DECIMAL32))
    check("BD1E23-decimal32", BigDecimal("1E23", MathContext.DECIMAL32))
    check("BD0.10000000149011612-decimal32", BigDecimal("0.10000000149011612", MathContext.DECIMAL32))
    fromFloat("BDdecimal(0.1f)-decimal32")
    check("BD5E-324-unlimited", BigDecimal("5E-324", MathContext.UNLIMITED))
    check("BD4.9E-324-unlimited", BigDecimal("4.9E-324", MathContext.UNLIMITED))
    check("BD0.1-unlimited", BigDecimal("0.1", MathContext.UNLIMITED))
    check("BD1E23-unlimited", BigDecimal("1E23", MathContext.UNLIMITED))
    check("BD0.10000000149011612-unlimited", BigDecimal("0.10000000149011612", MathContext.UNLIMITED))
    fromFloat("BDdecimal(0.1f)-unlimited")
