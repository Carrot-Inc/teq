import scala.annotation.meta.setter
class C { @(deprecated @setter)("setter-old", "1") var x: Int = 0 }
object O { def f(c: C): Unit = { c.x = 1 } }
