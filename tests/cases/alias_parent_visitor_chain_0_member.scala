type R[T] = java.nio.file.SimpleFileVisitor[T]
type Q[T] = R[T]
@main def capacity(): Unit =
  val q = new Q[String]() { def marker: Int = 1 }
  println(q != null)
