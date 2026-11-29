// Fin and CharSequence are provably disjoint, so the default case applies.
final class Fin
type M[X] = X match
  case CharSequence => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Fin] = 0
  println(v + 1)
