object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
def seed: M[Sink[? >: String]] = ???
val inferred = seed
val result: String = inferred
}
