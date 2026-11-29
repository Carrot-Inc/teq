// Fin | Array[Int] and Runnable are provably disjoint, so the default case applies.
final class Fin
type M[X] = X match
  case Runnable => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Fin | Array[Int]] = 0
  println(v + 1)
