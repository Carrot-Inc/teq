object O:
  extension (x: Int) def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    println(O.f(2)(3))
