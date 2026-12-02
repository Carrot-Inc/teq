trait A:
  extension (x: Int) def f(y: Int = 3): Int = x+y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x+y+10
class C extends B:
  extension (x: Int) override def f(y: Int): Int = x+y+20
object Main:
  def main(args: Array[String]): Unit =
    val c = new C; println(c.f(2)())
