package demo
package object api { @deprecated("package-member", "1") def f = 1 }
object O { val x = api.f }
