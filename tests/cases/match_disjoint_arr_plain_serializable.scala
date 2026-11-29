// Array implements Serializable on the JVM, but its JavaScript bases omit that interface.
type M[X] = X match
  case java.io.Serializable => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Array[Int]] = 1
  println(v + 1)
