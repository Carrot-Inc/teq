object Probe {
trait Has { type T }
class HasString extends Has { type T = String }
type Aux[A] = Has { type T = A }
type M[X] = X match { case Aux[a] => a }
val result = summon[scala.reflect.ClassTag[M[HasString]]]
}
