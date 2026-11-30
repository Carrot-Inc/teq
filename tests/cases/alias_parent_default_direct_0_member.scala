class C[T](a: Int = 5, b: Int = 3):
  def value: Int = 100 * a + b
@main def capacity(): Unit =
  val q = new C[String]() { def marker: Int = 1 }
  println(q.value)
