
object Probe {
type M[X] = X match { case List[a] => a }
def outer(xs: List[String]) = { def result: M[xs.type] = ???; () }
}
