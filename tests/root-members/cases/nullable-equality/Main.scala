@main def probe(): Unit =
  val nothing: Null = null
  println(1.eq(1))
  println(nothing == 1)
  val ref: AnyRef | Null = nothing
  println(ref eq null)
  println(ref ne null)
