class C:
  def ==(s: String): Boolean = false
@main def test(): Unit =
  val c = new C
  println(c.==(c))
