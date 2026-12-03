
object Probe {
class Inv[A]; type M[X] = X match { case Inv[a] => a }
def outer[A <: Inv[String]] = { type R[X] = X match { case _ => String }; def result(x: M[A]): R[Int] = x; () }
}
