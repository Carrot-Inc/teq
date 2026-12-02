class B:
  def capacity(x: Int): Int = x * 2
  def callCapacity: Int = capacity(3)
class C extends B:
  final val capacity = 16
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.callCapacity)
    println(c.capacity)
