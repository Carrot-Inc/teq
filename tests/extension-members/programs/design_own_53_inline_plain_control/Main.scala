class C:
  def f(x: Int): Int = 20
  inline def f(x: String): Int = 30
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.f(2)); println(c.f("s"))
