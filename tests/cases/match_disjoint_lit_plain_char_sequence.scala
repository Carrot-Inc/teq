// The literal widens to String, which derives from CharSequence, so the two cannot be proved disjoint.
type M[X] = X match
  case CharSequence => 1
  case _ => 0

@main def run(): Unit =
  val v: M["s"] = 1
  println(v + 1)
