object Probe { type M[X] = X match { case List[a] => a }; def f[A <: List[String]](x: M[A]): String = x }
