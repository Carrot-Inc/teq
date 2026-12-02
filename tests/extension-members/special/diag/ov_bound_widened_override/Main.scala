trait P:
  def f[T <: String](x: Int): Int = 1
class C extends P:
  override def f[T <: AnyRef](x: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f[String](0))
    println(a.f[String](0))
