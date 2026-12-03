object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
def result: M[Box[? <: String]] = ???
}
