trait A:
  def f[T <: AnyRef](x: Int): Int = 10
class B extends A:
  override def f[T <: String](x: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f[AnyRef](2))
