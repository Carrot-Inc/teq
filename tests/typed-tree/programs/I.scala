// a transparent inline method's inline parameter given a constant product, an ascribed literal and a throw
object I {
  transparent inline def k(inline x: Int): Int = x
  def a(): Int = k(2 * 3)
  def b(): Int = k((1: Int))
  def c(): Int = k(throw new Exception)
}
