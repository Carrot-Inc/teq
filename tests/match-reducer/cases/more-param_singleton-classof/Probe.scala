
object Probe {
type M[X] = X match { case List[a] => a }
def outer(xs: List[String]) = { val result = classOf[M[xs.type]]; () }
}
