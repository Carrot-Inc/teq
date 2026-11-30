// java.math.RoundingMode.compareTo returns the difference of ordinals.
object Main:
  def check(label: String, v: java.math.RoundingMode): Unit =
    println(label + " compareTo first\t" + (v.compareTo(java.math.RoundingMode.UP)))
  def main(args: Array[String]): Unit =
    check("UP", java.math.RoundingMode.UP)
    check("DOWN", java.math.RoundingMode.DOWN)
    check("CEILING", java.math.RoundingMode.CEILING)
    check("FLOOR", java.math.RoundingMode.FLOOR)
    check("HALF_UP", java.math.RoundingMode.HALF_UP)
    check("HALF_DOWN", java.math.RoundingMode.HALF_DOWN)
    check("HALF_EVEN", java.math.RoundingMode.HALF_EVEN)
    check("UNNECESSARY", java.math.RoundingMode.UNNECESSARY)
