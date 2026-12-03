
object Probe {
type M[X] = X match { case List[a] => a }
def outer(xs: List[String]) = { def result(x: Any): Boolean = x match { case _: M[xs.type] => true; case _ => false }; () }
}
