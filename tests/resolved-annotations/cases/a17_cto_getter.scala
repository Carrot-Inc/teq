import scala.annotation.{compileTimeOnly as cto}
import scala.annotation.meta.getter
class C(@(cto @getter)("getter-blocked") val x: Int)
object O { def f(c: C) = c.x }
