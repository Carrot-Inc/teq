class Box[A]
@main def probe(): Unit =
  val x: Any = new Box[Int]
  println(x match { case _: Box[List[?]] => "box"; case _ => "other" })
