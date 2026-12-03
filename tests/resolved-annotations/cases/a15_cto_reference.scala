object M { final val msg = "blocked-ref" }
object O { @scala.annotation.compileTimeOnly(M.msg) def f = 1; def g = f }
