@main def capacity(): Unit =
  val q = new java.nio.file.SimpleFileVisitor[String]() { def marker: Int = 1 }
  println(q != null)
