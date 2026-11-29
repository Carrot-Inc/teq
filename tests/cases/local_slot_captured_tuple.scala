// Two closure calls share mutable tuple components, and a nested initializer produces boxed Unit.
object Main:
  def cells(n: Long, s: String): String =
    var (x, y) = (n, s)
    val bump = () => { x = x + 1L; y = y + "!"; y + x }
    bump() + bump()
  def plain(n: Int): Any =
    val u: Unit = { val i = n + 1; println(i) }
    u
  def main(args: Array[String]): Unit =
    println(cells(2L, "a"))
    println(plain(6) == ())
