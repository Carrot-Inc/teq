package split
class A { def m(): String = "A" }
trait U extends A { override def m() = "U" }
trait T extends A with U { class I { def f = T.super[U].m() } }
trait Plain extends A { class I { def f = Plain.super.m() } }
