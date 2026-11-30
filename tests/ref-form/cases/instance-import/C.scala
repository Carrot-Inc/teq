package p
class D { val x: Int = 1 }
class C(val d: D) { import d.*; val rhs: Int = x; val arg: Int = d.x }
