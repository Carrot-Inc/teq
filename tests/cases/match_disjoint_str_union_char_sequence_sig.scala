// A signature may mention M[Fin | String] without forcing its reduction.
final class Fin
type M[X] = X match
  case CharSequence => 1
  case _ => 0
def f(x: M[Fin | String]): Unit = ()

@main def run(): Unit = ()
