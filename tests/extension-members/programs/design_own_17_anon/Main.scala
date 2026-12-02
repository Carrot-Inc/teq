trait A:
  extension (x: Int) def f: Int
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new A { extension (x: Int) def f: Int = x+10 }; println(a.f(2))
