
object Probe {
class Inv[A]; type M[X] = X match { case Inv[a] => a }
def outer[A <: Inv[String]] = { def result(x: Any): Boolean = x match { case _: M[A] => true; case _ => false }; () }
}
