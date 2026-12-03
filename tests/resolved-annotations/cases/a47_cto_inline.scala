object M { inline val msg = "blocked-inline" }
object O { @scala.annotation.compileTimeOnly(M.msg) def f = 1; def g = f }
