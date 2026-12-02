trait A:
  extension (x: Int) def f: Int = 1
object Main:
  def main(args: Array[String]): Unit =
    val offset = 20
    class B extends A:
      extension (x: Int) override def f: Int = x + offset
    val a: A = new B
    println(a.f(2))
