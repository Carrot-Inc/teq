package classlib
class A { def m(): String = "A" }
class B extends A { override def m(): String = "B"; class I { def f = B.super.m() } }
