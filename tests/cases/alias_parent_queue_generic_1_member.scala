//> using platform jvm
// std: scala-library
type Q[T] = java.util.concurrent.ArrayBlockingQueue[T]
@main def capacity(): Unit =
  val q = new Q[String](7) { def marker: Int = 1 }
  println(q.remainingCapacity())
