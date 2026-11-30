case class Box(x: Int):
  println("effect")
@main def probe(): Unit = println(echo({ val b = Box(7); 7 }))
