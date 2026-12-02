object Main:
  def main(args: Array[String]): Unit =
    val k = 10
    extension (x: Int) def f(y: Int): Int = x+y+k
    val g: Int => Int = 3.f
    println(g(2))
