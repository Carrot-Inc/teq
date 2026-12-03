object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
val result = classOf[M[Box[? <: String]]]
}
