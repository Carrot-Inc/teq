import scala.annotation.meta.getter
class C(@(deprecated @getter)("getter-old", "1") val x: Int)
object O { def f(c: C) = c.x }
