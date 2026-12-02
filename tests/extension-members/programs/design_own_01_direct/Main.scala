class C:
  extension (x: Int) def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    println(new C().f(3)(4))
