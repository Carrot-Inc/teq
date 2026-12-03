object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
def result: M[Sink[? >: String]] = ???
}
