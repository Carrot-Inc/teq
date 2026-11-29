// A closure updates the Long and String bound by separately typed tuple components.
object Main:
  def updated(n: Long, s: String): String =
    var (_, wide: Long) = (0, n)
    var (_, ref: String) = (0, s)
    val next = () => { wide += 1L; ref = ref + "!"; ref + wide }
    next() + next()
  def main(args: Array[String]): Unit =
    println(updated(2L, "a"))
