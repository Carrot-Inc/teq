//> using platform jvm
// std: scala-library
type Q = java.util.concurrent.ArrayBlockingQueue[String]
@main def capacity(): Unit =
  val q = new Q(7) { def marker: Int = 1 }
  println(q.remainingCapacity())
