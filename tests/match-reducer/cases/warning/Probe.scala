object Probe { type M[X] = X match { case Int => String }; def f(x: M[String]) = x }
