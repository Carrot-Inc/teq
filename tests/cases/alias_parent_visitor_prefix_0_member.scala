object Types:
  type Q[T] = java.nio.file.SimpleFileVisitor[T]
@main def capacity(): Unit =
  val q = new Types.Q[String]() { def marker: Int = 1 }
  println(q != null)
