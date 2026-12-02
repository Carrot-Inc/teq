trait A:
  extension (x: Int) def f: Int
  extension (x: String) def f: String
class B extends A:
  extension (x: String) def f: String = "twenty"
  extension (x: Int) def f: Int = 10
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2)); println(a.f("s"))
