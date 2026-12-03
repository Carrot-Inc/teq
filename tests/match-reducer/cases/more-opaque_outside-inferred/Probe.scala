object Defs { opaque type O = String }
object Probe {
type M[X] = X match { case String => String; case _ => Int }
def seed: M[Defs.O] = ???; val inferred = seed; val result: String = inferred
}
