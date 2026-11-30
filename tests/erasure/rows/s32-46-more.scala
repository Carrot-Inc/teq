// observe calls ps32_46_more.Probe focus
package ps32_46_more
class V(val c: Char) extends AnyVal
trait H { type Out <: V; def get: Out }
class Probe { def focus(h: H): Int = h.get.c.toInt }
