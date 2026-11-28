package traitlib
class A { def m(): String = "A" }
trait U extends A { override def m(): String = "U" }
trait T extends A { class I { def f = T.super.m() } }
