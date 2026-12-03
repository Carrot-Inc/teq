object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type K[A] = Int
type N[X] = M[K,X]
def seed: N[String] = ???
val inferred = seed
val result: String = inferred
}
