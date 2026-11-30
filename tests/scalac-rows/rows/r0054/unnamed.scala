@main def test(): Unit = {
  val `unnamed$x` = f
  def f = 1
  println(`unnamed$x`)
}
