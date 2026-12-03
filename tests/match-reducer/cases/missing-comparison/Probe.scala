object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type K[A] = Int
type N[X] = M[K,X]
type R[X] = X match { case _ => String }
def result(x: N[String]): R[String] = x
}
