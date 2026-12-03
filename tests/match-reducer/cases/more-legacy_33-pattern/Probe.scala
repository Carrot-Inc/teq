//> using options -source:3.3

object Probe {
type Aux[A] = { type T = A }; class C { type T = String }; type M[X] = X match { case Aux[a] => a }
def result(x: Any): Boolean = x match { case _: M[C] => true; case _ => false }
}
