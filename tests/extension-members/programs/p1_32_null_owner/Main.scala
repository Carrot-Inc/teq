trait A:
  extension (x: Int) def f: Int = 10
object Main:
  def main(args: Array[String]): Unit =
    val a: A = null
    try println(a.f(3)) catch { case _: NullPointerException => println("NPE") }
