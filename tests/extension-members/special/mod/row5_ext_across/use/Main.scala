import row5ext.A
class B extends A:
  extension (x: Int) override def f(using y: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2)(3))
