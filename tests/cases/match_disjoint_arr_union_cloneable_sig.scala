// A signature may mention M[Fin | Array[Int]] without forcing its reduction.
final class Fin
type M[X] = X match
  case Cloneable => 1
  case _ => 0
def f(x: M[Fin | Array[Int]]): Unit = ()

@main def run(): Unit = ()
