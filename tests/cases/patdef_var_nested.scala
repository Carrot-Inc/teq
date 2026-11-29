object Main:
  def main(args: Array[String]): Unit =
    var (a, Some(b)) = (2L, Some("a"))
    a += 1L
    b = b + "!"
    println(b + a)
