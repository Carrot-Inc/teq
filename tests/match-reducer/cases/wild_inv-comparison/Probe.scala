object Probe {
class Inv[A]
type M[X] = X match { case Inv[a] => a }
type R[X] = X match { case _ => String }
def result(x: M[Inv[? <: String]]): R[Inv[? <: String]] = x
}
