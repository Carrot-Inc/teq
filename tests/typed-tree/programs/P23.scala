// named arguments in another order than the parameters, one a braced block and one a unary plus
object P23_named {
  def f(a: Int, b: Int): Int = a - b
  def m(x: Int): Int = f(b = { x }, a = +x)
}
