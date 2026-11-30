type Q[T] = java.nio.file.SimpleFileVisitor[T]
@main def capacity(): Unit =
  val q = new Q[String]() {}
  println(q != null)
