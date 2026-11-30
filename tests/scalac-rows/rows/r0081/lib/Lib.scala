package probepkg
object Lib {
  def receiver: Object = { println("receiver"); new Object() }
  def sync(): Int = receiver.synchronized(7)
  def curried(): Int = {
    class C(x: Int)(y: Int) { def sum: Int = x + y }
    new C(2)(3).sum
  }
}
