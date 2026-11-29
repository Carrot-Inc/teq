// String derives from Comparable[String], so the two cannot be proved disjoint.
type M[X] = X match
  case Comparable[?] => 1
  case _ => 0

@main def run(): Unit =
  val v: M[String] = 1
  println(v + 1)
