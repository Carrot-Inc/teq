object Probe {
type M[F[_], X] = X match { case F[a] => a; case _ => String }
type K[A] = Int
type N[X] = M[K,X]
val result = summon[scala.reflect.ClassTag[N[String]]]
}
