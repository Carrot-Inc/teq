object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
def seed: M[Box[? <: String]] = ???
val inferred = seed
val result: String = inferred
}
