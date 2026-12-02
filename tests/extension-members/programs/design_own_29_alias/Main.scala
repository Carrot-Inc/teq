type N = Int
trait A:
  extension (x: N) def f: Int = 10
class C extends A:
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val c: A = new C; println(c.f(2))
