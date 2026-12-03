object Probe {
class Box[+A](val value: A)
type M[X] = X match { case Box[a] => a }
val result = summon[scala.reflect.ClassTag[M[Box[? <: String]]]]
}
