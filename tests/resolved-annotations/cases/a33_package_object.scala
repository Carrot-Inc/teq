package demo
@deprecated("package-old", "1") package object api { def f = 1 }
object O { val x = api.f }
