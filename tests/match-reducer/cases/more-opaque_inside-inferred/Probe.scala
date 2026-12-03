
object Probe {
opaque type O = String
type M[X] = X match { case String => String; case _ => Int }
def seed: M[O] = ???; val inferred = seed; val result: String = inferred
}
