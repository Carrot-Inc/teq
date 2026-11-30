object Types:
  type Q[T] = java.nio.file.SimpleFileVisitor[T]
@main def capacity(): Unit =
  val q = new Types.Q[String]() {}
  println(q != null)
