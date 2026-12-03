object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type N[X] = M[[a] =>> Int,X]
type R[X] = X match { case _ => String }
def result(x: N[String]): R[String] = x
}
