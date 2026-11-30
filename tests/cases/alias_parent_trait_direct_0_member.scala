trait Parent[T]:
  def inherited: Int = 19
@main def capacity(): Unit =
  val q = new Parent[String]() { def marker: Int = 1 }
  println(q.inherited)
