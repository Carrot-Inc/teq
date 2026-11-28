package decl
class A { def m(): String = "A" }
trait U extends A { override def m() = "U" }
trait T extends A with U { class I { def f = T.super[U].m() } }
