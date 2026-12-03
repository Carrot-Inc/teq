object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
def result: M[Inv[? <: String]] = ???
}
