
object Probe {
type M[X] = X match { case List[a] => a }
def outer(xs: List[String]) = { def seed: M[xs.type] = ???; val inferred = seed; val result: String = inferred; () }
}
