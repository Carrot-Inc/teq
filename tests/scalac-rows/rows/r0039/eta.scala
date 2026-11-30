@main def test(): Unit = {
  def f(a: Int, b: Int = 2): Int = a + b
  val g: Int => Int = f
  println(g(1))
}
