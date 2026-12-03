object Defs { opaque type O = String }
object Probe {
type M[X] = X match { case String => String; case _ => Int }
def result(x: Any): Boolean = x match { case _: M[Defs.O] => true; case _ => false }
}
