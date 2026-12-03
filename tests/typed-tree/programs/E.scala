// a braced block of one expression as a method's argument
object E {
  def f(x: Int) = x
  def m(x: Int) = f({ x + 1 })
}
