// java.lang.Byte | java.lang.Boolean and CharSequence are provably disjoint, so the default case applies.
type M[X] = X match
  case CharSequence => 1
  case _ => 0

@main def run(): Unit =
  val v: M[java.lang.Byte | java.lang.Boolean] = 0
  println(v + 1)
