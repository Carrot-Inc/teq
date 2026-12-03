object Probe {
trait Has { type T }
class HasString extends Has { type T = String }
type Aux[A] = Has { type T = A }
type M[X] = X match { case Aux[a] => a }
def result(x: Any): Boolean = x match { case _: M[HasString] => true; case _ => false }
}
