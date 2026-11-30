package p
object O { def f(i: Int = 1): Int = i }
class C { import O.*; val a: Int = f(); val b: Int = O.f() }
