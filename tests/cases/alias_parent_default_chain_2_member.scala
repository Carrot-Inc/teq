class C[T](a: Int = 5, b: Int = 3):
  def value: Int = 100 * a + b
type R[T] = C[T]
type Q[T] = R[T]
@main def capacity(): Unit =
  val q = new Q[String](7, 11) { def marker: Int = 1 }
  println(q.value)
