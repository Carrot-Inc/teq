class V(val n: Int) extends AnyVal:
  extension (x: Int) def f: Int = n+x
object Main:
  def main(args: Array[String]): Unit =
    println(new V(10).f(2))
