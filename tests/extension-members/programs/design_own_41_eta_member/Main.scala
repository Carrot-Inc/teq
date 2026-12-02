class C:
  extension (x: Int) def f: Int = x+10
object Main:
  def main(args: Array[String]): Unit =
    val c = new C; val h: Int => Int = c.f; println(h(2))
