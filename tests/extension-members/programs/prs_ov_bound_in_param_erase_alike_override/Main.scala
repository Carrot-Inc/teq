trait P:
  def f[T <: Serializable](x: T): Int = 1
class C extends P:
  override def f[T <: Serializable & Comparable[?]](x: T): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f("s"))
    println(a.f("s"))
