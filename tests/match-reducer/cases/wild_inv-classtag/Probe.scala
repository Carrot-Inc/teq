object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
val result = summon[scala.reflect.ClassTag[M[Inv[? <: String]]]]
}
