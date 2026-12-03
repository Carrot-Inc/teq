
object Probe {
class Inv[A]; type M[X] = X match { case Inv[a] => a }
def outer[A <: Inv[String]] = { val result = classOf[M[A]]; () }
}
