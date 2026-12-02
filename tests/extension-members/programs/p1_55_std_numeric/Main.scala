class B extends scala.math.Numeric.InfixNumericOps:
  extension (x: String) def +(y: String): String = "bad"
object Main:
  def main(args: Array[String]): Unit =
    val a: scala.math.Numeric.InfixNumericOps = new B
    import a.*
    println(BigInt(3) + BigInt(4))
