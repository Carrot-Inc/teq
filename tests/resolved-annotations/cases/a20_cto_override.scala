trait A { @scala.annotation.compileTimeOnly("base") def f: Int }
class B extends A { def f = 1 }
object O { def g(b: B) = b.f }
