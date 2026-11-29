// Array[Int] and Runnable are provably disjoint, so the default case applies.
type M[X] = X match
  case Runnable => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Array[Int]] = 0
  println(v + 1)
