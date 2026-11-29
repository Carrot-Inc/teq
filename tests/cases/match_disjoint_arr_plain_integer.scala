// Array[Int] and java.lang.Integer are provably disjoint, so the default case applies.
type M[X] = X match
  case java.lang.Integer => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Array[Int]] = 0
  println(v + 1)
