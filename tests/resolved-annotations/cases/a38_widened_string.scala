object M { final val msg: String = "widened" }
object O { @scala.annotation.compileTimeOnly(M.msg) def f = 1; def g = f }
