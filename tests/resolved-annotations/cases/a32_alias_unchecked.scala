object O { type U = scala.unchecked; def f(x: Option[Int]): Int = (x: @U) match { case Some(n) => n } }
