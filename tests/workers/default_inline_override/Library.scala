trait Cmp:
  def compare(a: Any, b: Any): Boolean
object Library extends Cmp:
  inline def compare(a: Any, b: Any): Boolean = a == b
  def defaulted(a: Boolean = compare(7, 7L)): Boolean = a
