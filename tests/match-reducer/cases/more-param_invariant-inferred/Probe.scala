
object Probe {
class Inv[A]; type M[X] = X match { case Inv[a] => a }
def outer[A <: Inv[String]] = { def seed: M[A] = ???; val inferred = seed; val result: String = inferred; () }
}
