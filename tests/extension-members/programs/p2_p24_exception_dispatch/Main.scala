trait A:
  extension (x: Int) def f: Int = 1
class B extends A:
  extension (x: Int) override def f: Int = throw new IllegalArgumentException("b")
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    try println(a.f(2)) catch { case e: IllegalArgumentException => println(e.getMessage) }
