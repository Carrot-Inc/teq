trait A:
  extension (x: Int) def f(y: => Int): Int = 1
class B extends A:
  extension (x: Int) override def f(y: => Int): Int = x+y+y
object Main:
  def main(args: Array[String]): Unit =
    var n = 0
    val a: A = new B
    println(a.f(2)({n += 1; n}))
    println(n)
