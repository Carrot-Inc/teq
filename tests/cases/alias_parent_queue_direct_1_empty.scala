//> using platform jvm
// std: scala-library
@main def capacity(): Unit =
  val q = new java.util.concurrent.ArrayBlockingQueue[String](7) {}
  println(q.remainingCapacity())
