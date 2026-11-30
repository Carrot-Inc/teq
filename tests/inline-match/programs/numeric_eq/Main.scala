inline def same(inline a: Any, inline b: Any): String = inline if a == b then "equal" else "unequal"
object Main:
 def main(args: Array[String]): Unit =
  println(same(1, 1L))
  println(same(0.0, -0.0))
  println(same(Double.NaN, Double.NaN))
