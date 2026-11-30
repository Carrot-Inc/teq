// A java.math.RoundingMode constant reports its declaring enum.
object Main:
  def main(args: Array[String]): Unit =
    println("declaring class\t" + (java.math.RoundingMode.UP.getDeclaringClass == classOf[java.math.RoundingMode]))
