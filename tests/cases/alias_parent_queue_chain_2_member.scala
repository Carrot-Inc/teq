//> using platform jvm
// std: scala-library
type R[T] = java.util.concurrent.ArrayBlockingQueue[T]
type Q[T] = R[T]
@main def capacity(): Unit =
  val q = new Q[String](7, true) { def marker: Int = 1 }
  println(q.remainingCapacity())
  val bytes = new java.io.ByteArrayOutputStream()
  val stream = new java.io.ObjectOutputStream(bytes)
  stream.writeObject(q)
  stream.close()
  println(bytes.toString("ISO-8859-1").contains("ReentrantLock$FairSync"))
