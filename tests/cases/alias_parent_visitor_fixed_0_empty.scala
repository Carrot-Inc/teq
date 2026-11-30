type Q = java.nio.file.SimpleFileVisitor[String]
@main def capacity(): Unit =
  val q = new Q() {}
  println(q != null)
