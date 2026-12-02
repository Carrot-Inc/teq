object A { @deprecated("old", "1") def old = 1; val x = old; def f(x: Option[Int]) = x match { case Some(v) => v } }
