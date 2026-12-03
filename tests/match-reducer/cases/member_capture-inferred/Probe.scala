object Probe {
trait Has { type T }
class HasString extends Has { type T = String }
type Aux[A] = Has { type T = A }
type M[X] = X match { case Aux[a] => a }
def seed: M[HasString] = ???
val inferred = seed
val result: String = inferred
}
