object Defs { type MC[X] = X match { case Int => Int } }
object Probe { def f[A] = summon[scala.reflect.ClassTag[Defs.MC[String]]] }
