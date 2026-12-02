trait A:
  extension (x: => Int) def f: Int = x
class B extends A:
  extension (x: => Int) override def f: Int = x+x
object Main:
  def main(args: Array[String]): Unit =
    var n = 0
    val a: A = new B
    println(a.f({n += 1; n}))
    println(n)
