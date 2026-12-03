// an ascription to an annotated type, and one to a type alias declared in the same block
object A {
  def m(x: Int): Int = (x: Int @unchecked)
  def local(x: Int): Int = { type I = Int; (x: I) }
}
