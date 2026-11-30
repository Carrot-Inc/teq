@main def probe(): Unit =
  println(1.eq(2))
  val absent: AnyRef | Null = null
  println(absent eq null)
  println(absent ne null)
