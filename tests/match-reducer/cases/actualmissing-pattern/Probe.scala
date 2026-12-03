object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type N[X] = M[[a] =>> Int,X]
def result(x: Any): Boolean = x match { case _: N[String] => true; case _ => false }
}
