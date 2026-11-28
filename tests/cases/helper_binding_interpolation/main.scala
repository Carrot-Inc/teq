object Main:
  def render(x: Int, context: StringContext): Unit =
    println(s"value=$x")
    println(raw"raw\n$x")
    println(context.s(x))
    println(context.raw(x))

  def main(args: Array[String]): Unit =
    render(7, StringContext("<", ">"))
