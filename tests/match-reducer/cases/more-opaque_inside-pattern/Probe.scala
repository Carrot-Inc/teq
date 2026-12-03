
object Probe {
opaque type O = String
type M[X] = X match { case String => String; case _ => Int }
def result(x: Any): Boolean = x match { case _: M[O] => true; case _ => false }
}
