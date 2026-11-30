class Plain

@main def probe(): Unit =
  val ref = new Plain
  println(ref.toString().startsWith("Plain@"))
  println(ref.equals(ref))
  println(ref != new Plain)
