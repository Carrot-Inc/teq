class C[T](a: Int, b: Int):
  def this(a: Int) = this(a, 3)
  def value: Int = 100 * a + b
type Q[T] = C[T]
@main def capacity(): Unit =
  val q = new Q[String](7, 11) { def marker: Int = 1 }
  println(q.value)
