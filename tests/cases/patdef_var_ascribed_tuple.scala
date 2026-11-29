// A closure updates both variables bound by a mutable tuple with a whole-pattern type ascription.
object Main:
  def updated(n: Long, s: String): String =
    var (wide, ref): (Long, String) = (n, s)
    val next = () => { wide += 1L; ref = ref + "!"; ref + wide }
    next() + next()
  def main(args: Array[String]): Unit =
    println(updated(2L, "a"))
