class Outer(val n: Int):
  object A:
    extension (x: Int) def f: Int = x+n
object Main:
  def main(args: Array[String]): Unit =
    val o = new Outer(20)
    println(o.A.f(2))
