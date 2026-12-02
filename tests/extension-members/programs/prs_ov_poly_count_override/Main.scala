trait P:
  def f[T](x: Int): Int = 1
class C extends P:
  override def f[T, U](x: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f[Int, Int](0))
    println(a.f[Int](0))
