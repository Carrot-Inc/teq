inline def no: Boolean = false
@main def test(): Unit = {
  val x = if no then f else 1
  def f = 2
  println(x)
}
