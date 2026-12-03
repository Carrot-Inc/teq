object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type N[X] = M[[a] =>> Int,X]
val result = classOf[N[String]]
}
