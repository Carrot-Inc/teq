object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
def seed: M[Inv[? <: String]] = ???
val inferred = seed
val result: String = inferred
}
