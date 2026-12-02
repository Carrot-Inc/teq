class Outer(val n: Int):
  class Inner:
    extension (x: Int) def f: Int = x+n
object Main:
  def main(args: Array[String]): Unit =
    val o = new Outer(9); println(new o.Inner().f(2))
