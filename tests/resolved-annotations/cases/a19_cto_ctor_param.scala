class C(@scala.annotation.compileTimeOnly("param-only") val x: Int)
object O { def f(c: C) = c.x }
