// Runnable and Array[Int] are provably disjoint, so the default case applies.
type M[X] = X match
  case Array[Int] => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Runnable] = 0
  println(v + 1)
