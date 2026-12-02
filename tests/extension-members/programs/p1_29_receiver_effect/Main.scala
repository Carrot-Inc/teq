trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
object Main:
  def main(args: Array[String]): Unit =
    var n = 0
    def next(): Int = { n += 1; n }
    val a: A = new B
    println(a.f(next())(next()))
    println(n)
