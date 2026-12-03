import scala.annotation.{compileTimeOnly as cto}
import scala.annotation.meta.param
class C(@(cto @param)("param-blocked") val x: Int)
object O { def f(c: C) = c.x }
