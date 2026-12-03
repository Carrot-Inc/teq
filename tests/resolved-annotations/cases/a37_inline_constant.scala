object M { inline val msg = "inline-old" }
object O { @deprecated(M.msg, "1") def f = 1; def g = f }
