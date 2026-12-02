trait A:
  extension (x: Int) inline def f: Int = x+10
class B extends A
object Main:
  def main(args: Array[String]): Unit =
    val b = new B; println(b.f(2))
