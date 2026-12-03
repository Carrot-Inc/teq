object Defs { type MC[X] = X match { case Int => Int } }
object Probe { def f[A] = classOf[Defs.MC[String]] }
