
object Probe {
class Inv[A]; type M[X] = X match { case Inv[a] => a }
def outer[A <: Inv[String]] = { val result = summon[scala.reflect.ClassTag[M[A]]]; () }
}
