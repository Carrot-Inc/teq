trait A:
  extension (x: Int) def f: Int = 10
object Main:
  def main(args: Array[String]): Unit =
    val n = 20
    class B extends A:
      extension (x: Int) override def f: Int = n + x
    val a: A = new B
    println(a.f(3))
