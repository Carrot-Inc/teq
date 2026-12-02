trait A:
  extension (x: Int) def f: Int = 10
class Container(val n: Int):
  object B extends A:
    extension (x: Int) override def f: Int = n + x
object Main:
  def main(args: Array[String]): Unit =
    val c = new Container(20)
    val a: A = c.B
    println(a.f(3))
