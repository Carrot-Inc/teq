package session
class P { val m: String = "p" }
object Reader { def read(h: P): String = h.m }
