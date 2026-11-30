class C[T](a: Int = 5, b: Int = 3):
  def value: Int = 100 * a + b
type Q = C[String]
@main def capacity(): Unit =
  val q = new Q(7) {}
  println(q.value)
