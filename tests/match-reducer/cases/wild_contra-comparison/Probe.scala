object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
type R[X] = X match { case _ => String }
def result(x: M[Sink[? >: String]]): R[Sink[? >: String]] = x
}
