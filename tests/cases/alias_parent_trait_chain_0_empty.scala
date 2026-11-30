trait Parent[T]:
  def inherited: Int = 19
type R[T] = Parent[T]
type Q[T] = R[T]
@main def capacity(): Unit =
  val q = new Q[String]() {}
  println(q.inherited)
