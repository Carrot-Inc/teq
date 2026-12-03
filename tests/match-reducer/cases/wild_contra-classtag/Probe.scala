object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
val result = summon[scala.reflect.ClassTag[M[Sink[? >: String]]]]
}
