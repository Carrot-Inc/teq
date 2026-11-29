// String's Comparable[String] base has an invariant argument disjoint from Int.
final class Fin
type M[X] = X match
  case Comparable[Int] => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Fin | String] = 0
  println(v + 1)
