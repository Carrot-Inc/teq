class Caller:
  def invoke(): Unit =
    (new Object).clone()
    println("returned")

@main def probe(): Unit = new Caller().invoke()
