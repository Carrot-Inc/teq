object Main:
  def main(args: Array[String]): Unit =
    var Some(x) = Some(2L)
    def bump(): Unit = { x = x + 1L }
    bump()
    bump()
    println(x)
