//> using platform jvm
// std: scala-library
object Types:
  type Q[T] = java.util.concurrent.ArrayBlockingQueue[T]
@main def capacity(): Unit =
  val q = new Types.Q[String](7, true) { def marker: Int = 1 }
  println(q.remainingCapacity())
  val bytes = new java.io.ByteArrayOutputStream()
  val stream = new java.io.ObjectOutputStream(bytes)
  stream.writeObject(q)
  stream.close()
  println(bytes.toString("ISO-8859-1").contains("ReentrantLock$FairSync"))
