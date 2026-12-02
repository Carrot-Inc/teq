class C:
  def f(x: String): Int = 30
  extension (x: Int) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val c = new C; println(c.f("s")); println(c.f(2))
