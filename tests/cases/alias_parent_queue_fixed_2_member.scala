//> using platform jvm
// std: scala-library
type Q = java.util.concurrent.ArrayBlockingQueue[String]
@main def capacity(): Unit =
  val q = new Q(7, true) { def marker: Int = 1 }
  println(q.remainingCapacity())
  val bytes = new java.io.ByteArrayOutputStream()
  val stream = new java.io.ObjectOutputStream(bytes)
  stream.writeObject(q)
  stream.close()
  println(bytes.toString("ISO-8859-1").contains("ReentrantLock$FairSync"))
