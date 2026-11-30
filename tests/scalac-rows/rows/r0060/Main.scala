case class Box(x: Int):
  println("effect")
@main def probe(): Unit = println(echo(Box(7).x))
