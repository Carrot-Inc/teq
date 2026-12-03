object Probe {
trait Has { type T }
class HasString extends Has { type T = String }
type Aux[A] = Has { type T = A }
type M[X] = X match { case Aux[a] => a }
type R[X] = X match { case _ => String }
def result(x: M[HasString]): R[HasString] = x
}
