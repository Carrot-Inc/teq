case class P(n: Long, s: String)
object Main:
  def main(args: Array[String]): Unit =
    var P(a, b) = P(2L, "a")
    a += 1L
    b = b + "!"
    println(b + a)
