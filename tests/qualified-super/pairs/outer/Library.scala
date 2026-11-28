package outer
class B {
 def m(): String = "outer"
 class I { def m(): String = "inner"; inline def f: String = B.this.m() }
}
