object Probe { type K[A] = Int; type M[X] = X match { case String => String; case K[a] => a }; val x: M[String] = "ok" }
