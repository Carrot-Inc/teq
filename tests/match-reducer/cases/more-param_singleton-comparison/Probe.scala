
object Probe {
type M[X] = X match { case List[a] => a }
def outer(xs: List[String]) = { type R[X] = X match { case _ => String }; def result(x: M[xs.type]): R[Int] = x; () }
}
