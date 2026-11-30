//> using platform jvm
// std: scala-library
object Types:
  type Q[T] = java.util.concurrent.ArrayBlockingQueue[T]
@main def capacity(): Unit =
  val q = new Types.Q[String](7) { def marker: Int = 1 }
  println(q.remainingCapacity())
