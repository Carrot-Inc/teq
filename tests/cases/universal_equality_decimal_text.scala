// BigDecimal takes the JDK decimal representation, including for subnormal Doubles.
// On JavaScript the scala-library body reads the platform's Double.toString.
object universal_equality_decimal_text:
  def show(label: String, d: Double): Unit =
    println(label + "/apply " + BigDecimal(d).toString)
    println(label + "/decimal " + BigDecimal.decimal(d).toString)
  def main(args: Array[String]): Unit =
    show("Double.MinPositiveValue", (Double.MinPositiveValue))
    show("-Double.MinPositiveValue", -(Double.MinPositiveValue))
    show("2*Double.MinPositiveValue", (2 * Double.MinPositiveValue))
    show("-2*Double.MinPositiveValue", -(2 * Double.MinPositiveValue))
    show("1e23", (1e23))
    show("-1e23", -(1e23))
    show("2e-323", (2e-323))
    show("-2e-323", -(2e-323))
    show("0.001", (0.001))
    show("-0.001", -(0.001))
    show("1.0E-5", (1.0E-5))
    show("-1.0E-5", -(1.0E-5))
    show("9.9E-324", (9.9E-324))
    show("-9.9E-324", -(9.9E-324))
    show("5e-324*3", (5e-324 * 3))
    show("-5e-324*3", -(5e-324 * 3))
    show("1e22", (1e22))
    show("-1e22", -(1e22))
    show("4.35E-322", (4.35E-322))
    show("-4.35E-322", -(4.35E-322))
