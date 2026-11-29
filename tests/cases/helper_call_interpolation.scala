object Main:
  def f(): Int = { println("f"); 1 }
  def g(fail: Boolean): Int =
    println("g")
    if fail then throw new IllegalStateException("g")
    2
  def render(fail: Boolean): Unit =
    try println(s"<${f()}>:${g(fail)}")
    catch case _: IllegalStateException => println("caught s")
    try println(raw"<${f()}>\n${g(fail)}")
    catch case _: IllegalStateException => println("caught raw")
  def context(ctx: StringContext): Unit =
    println(ctx.s(f(), g(false)))
    println(ctx.raw(f(), g(false)))
  def main(args: Array[String]): Unit =
    render(false)
    render(true)
    context(StringContext("<", ":", ">"))
