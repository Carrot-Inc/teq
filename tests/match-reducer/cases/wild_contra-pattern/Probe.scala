object Probe {
trait Sink[-A]
type M[X] = X match { case Sink[a] => a }
def result(x: Any): Boolean = x match { case _: M[Sink[? >: String]] => true; case _ => false }
}
