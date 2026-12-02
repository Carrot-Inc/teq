trait A:
  extension (x: Int) def f[T <: AnyRef]: Int = 10
class B extends A:
  extension (x: Int) override def f[T <: String]: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    import a.*
    println(2.f[AnyRef])
