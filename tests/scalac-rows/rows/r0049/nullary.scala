@main def test(): Unit =
  def toString(): String = "local"
  val x: String = toString
  println(x)
