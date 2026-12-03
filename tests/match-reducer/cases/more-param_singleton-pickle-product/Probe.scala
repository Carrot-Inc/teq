object Probe { type M[X] = X match { case List[a] => a }; def result(xs: List[String]): M[xs.type] = ??? }
