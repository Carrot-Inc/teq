trait A:
  def f[T <: Number](x: T): Int = 10
  def f(x: CharSequence): Int = 30
class B extends A:
  override def f[T <: Number](x: T): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(Integer.valueOf(1)))
    println(a.f("s"))
