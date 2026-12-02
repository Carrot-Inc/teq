object Main { def f(x: Any) = { object E { def unapply(x: Int): String = "x" }; x match { case E(a) => a } } }
