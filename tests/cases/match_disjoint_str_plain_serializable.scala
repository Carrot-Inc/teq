// String implements Serializable in the JDK, but its modeled bases omit that interface.
type M[X] = X match
  case java.io.Serializable => 1
  case _ => 0

@main def run(): Unit =
  val v: M[String] = 1
  println(v + 1)
