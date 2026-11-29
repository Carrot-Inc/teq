package literalaccessor

@main def run(): Unit =
  val c = new C
  println((c.read(2), c.inline$h("x")))
