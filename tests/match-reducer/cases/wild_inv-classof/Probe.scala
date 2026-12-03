object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
val result = classOf[M[Inv[? <: String]]]
}
