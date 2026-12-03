// an array spread into a transparent inline method's inline repeated parameter
object R {
  transparent inline def size(inline xs: Int*): Int = xs.size
  def m(xs: Array[Int]): Int = size(xs*)
}
