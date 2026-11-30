type Q[T] = java.nio.file.SimpleFileVisitor[T]
@main def capacity(): Unit =
  val q = new Q[String]() { def marker: Int = 1 }
  println(q != null)
