object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
def result(x: Any): Boolean = x match { case _: M[Inv[? <: String]] => true; case _ => false }
}
