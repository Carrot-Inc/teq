package boundary
trait H { val m: String }
object Reader { def read(h: H): String = h.m }
