class C[T](a: Int, b: Int):
  def this(a: Int) = this(a, 3)
  def value: Int = 100 * a + b
@main def capacity(): Unit =
  val q = new C[String](7) { def marker: Int = 1 }
  println(q.value)
