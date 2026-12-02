trait P:
  def f(using x: Int): Int = 1
class C extends P:
  override def f(x: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f(0))
    println({ given Int = 0; a.f })
