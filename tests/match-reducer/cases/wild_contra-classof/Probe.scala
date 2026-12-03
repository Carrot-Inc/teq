object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
val result = classOf[M[Sink[? >: String]]]
}
