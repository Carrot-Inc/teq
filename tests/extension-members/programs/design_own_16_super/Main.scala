trait A:
  extension (x: Int) def f(y: Int = 3): Int = x+y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = super.f(x)()+10
object Main:
  def main(args: Array[String]): Unit =
    val b = new B; import b.*; println(2.f(8))
