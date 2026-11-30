class Caller:
  def invoke(): Unit =
    (new Object).finalize()
    println("returned")

@main def probe(): Unit = new Caller().invoke()
