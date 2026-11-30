type Q = java.nio.file.SimpleFileVisitor[String]
@main def capacity(): Unit =
  val q = new Q() { def marker: Int = 1 }
  println(q != null)
