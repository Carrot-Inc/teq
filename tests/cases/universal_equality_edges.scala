// BoxesRunTime compares by the wider boxed kind and dispatches to ScalaNumber.equals.
// JavaScript represents Char as String and shares a number representation across boxed kinds.
object universal_equality_edges:
  def same(a: Any, b: Any): Boolean = a == b
  def show(label: String, a: Any, b: Any): Unit =
    println(label + " " + same(a, b) + " " + (a.## == b.##) + " " + a.## + " " + b.##)

  def main(args: Array[String]): Unit =
    show("Char/F65.5", 'A', 65.5f)
    show("F65.5/Char", 65.5f, 'A')
    show("Char/D65.5", 'A', 65.5)
    show("D65.5/Char", 65.5, 'A')
    show("F65.5/D65.5", 65.5f, 65.5)
    show("D65.5/F65.5", 65.5, 65.5f)
    show("WideLong/WideDouble", 9007199254740993L, 9007199254740992.0)
    show("WideDouble/WideLong", 9007199254740992.0, 9007199254740993L)
    show("IntMax/RoundedFloat", Int.MaxValue, 2147483648.0f)
    show("RoundedFloat/IntMax", 2147483648.0f, Int.MaxValue)
    show("MidLong/NextFloat", 4611686293305294849L, 4611686568183201792.0f)
    show("NextFloat/MidLong", 4611686568183201792.0f, 4611686293305294849L)
    show("FNaN/FNaN", Float.NaN, Float.NaN)
    show("DNaN/DNaN", Double.NaN, Double.NaN)
    show("FNaN/DNaN", Float.NaN, Double.NaN)
    show("DNaN/FNaN", Double.NaN, Float.NaN)
    show("F-0/F+0", -0.0f, 0.0f)
    show("F+0/F-0", 0.0f, -0.0f)
    show("D-0/D+0", -0.0, 0.0)
    show("D+0/D-0", 0.0, -0.0)
    show("F-0/D+0", -0.0f, 0.0)
    show("D+0/F-0", 0.0, -0.0f)
    show("MinDouble/BD5e-324", Double.MinPositiveValue, BigDecimal("5E-324"))
    show("BD5e-324/MinDouble", BigDecimal("5E-324"), Double.MinPositiveValue)
    show("MinDouble/BD4.9e-324", Double.MinPositiveValue, BigDecimal("4.9E-324"))
    show("BD4.9e-324/MinDouble", BigDecimal("4.9E-324"), Double.MinPositiveValue)
    show("MinDouble/BD5e-324-p1", Double.MinPositiveValue, BigDecimal("5E-324", new java.math.MathContext(1)))
    show("BD5e-324-p1/MinDouble", BigDecimal("5E-324", new java.math.MathContext(1)), Double.MinPositiveValue)
