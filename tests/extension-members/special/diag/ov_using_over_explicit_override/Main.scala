trait P:
  def f(x: Int): Int = 1
class C extends P:
  override def f(using x: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println({ given Int = 0; b.f })
    println(a.f(0))
