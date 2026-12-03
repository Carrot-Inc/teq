@deprecated(C.msg, "1") class C
object C { final val msg = "companion-old" }
object O { val c = new C }
