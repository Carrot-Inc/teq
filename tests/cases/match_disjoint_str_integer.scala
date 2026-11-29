// Fin | String and java.lang.Integer are provably disjoint, so the default case applies.
final class Fin
type M[X] = X match
  case java.lang.Integer => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Fin | String] = 0
  println(v + 1)
