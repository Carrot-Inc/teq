trait A:
  extension (x: Int) def f(g: Int ?=> Int): Int = 1
class B extends A:
  extension (x: Int) override def f(g: Int ?=> Int): Int = g(using x)
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2)(summon[Int] + 20))
