trait A:
  extension (x: Int) def f(y: Int): Int = 1
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    var n = 0
    def owner(): A = { n += 1; new B }
    def arg(): Int = { n += 10; n }
    println(owner().f(arg())(arg()))
    println(n)
