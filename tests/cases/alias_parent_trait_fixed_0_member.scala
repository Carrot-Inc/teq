trait Parent[T]:
  def inherited: Int = 19
type Q = Parent[String]
@main def capacity(): Unit =
  val q = new Q() { def marker: Int = 1 }
  println(q.inherited)
