trait P:
  def f[T](x: T): Int = 1
class C extends P:
  override def f[U](x: U): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f(0))
    println(a.f(0))
