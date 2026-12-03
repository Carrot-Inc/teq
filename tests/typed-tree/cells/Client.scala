// a call of an inline method of another module, read from that module's products
object Client {
  def m(x: Int): Int = lib.L.g(x)
}
