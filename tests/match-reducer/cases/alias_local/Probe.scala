object Probe { def f = { type Alias[A] = List[A]; type M[X] = X match { case Alias[a] => a }; val x: M[List[String]] = "ok"; x }; val s: String = f }
