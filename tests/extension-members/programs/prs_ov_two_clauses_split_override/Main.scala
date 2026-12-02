trait P:
  def f(x: Int)(y: Int): Int = 1
class C extends P:
  override def f(x: Int, y: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f(0, 0))
    println(a.f(0)(0))
