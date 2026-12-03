object Probe { type M[X] = X match { case List[a] => a }; def f(xs: List[String])(x: M[xs.type]): String = x }
