object Counter:
  var n: Int = 0
  def next(): Int = { n += 1; n }
trait A:
  extension (x: Int) def f(y: Int = Counter.next()): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x + y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)())
    println(Counter.n)
