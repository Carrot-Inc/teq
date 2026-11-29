// Repeated closure calls update the Long and String variables bound by Some patterns.
object Main:
  def wide(n: Long): Long =
    var Some(x) = Some(n)
    val next = () => { x += 1L; x }
    next() + next()
  def ref(s: String): String =
    var Some(x) = Some(s)
    val next = () => { x = x + "!"; x }
    next() + next()
  def main(args: Array[String]): Unit =
    println(wide(2L))
    println(ref("a"))
