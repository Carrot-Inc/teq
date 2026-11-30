//> using platform jvm
// std: scala-library
type R[T] = java.util.concurrent.ArrayBlockingQueue[T]
type Q[T] = R[T]
@main def capacity(): Unit =
  val q = new Q[String](7) {}
  println(q.remainingCapacity())
