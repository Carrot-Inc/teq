object Probe { type M[F[_], X] = X match { case F[a] => a }; def f[F[_]](x: M[F,F[String]]): String = x }
