object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
type R[X] = X match { case _ => String }
def result(x: M[Box[? <: String]]): R[Box[? <: String]] = x
}
