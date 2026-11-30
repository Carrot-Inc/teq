trait Parent[T]:
  def inherited: Int = 19
type Q[T] = Parent[T]
@main def capacity(): Unit =
  val q = new Q[String]() { def marker: Int = 1 }
  println(q.inherited)
