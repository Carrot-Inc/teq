@deprecated(B.msg, "1") object A { final val msg = "a" }
@deprecated(A.msg, "1") object B { final val msg = "b" }
object O { val x = A.msg + B.msg }
