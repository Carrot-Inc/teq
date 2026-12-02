trait R1; trait R2
trait A { def f(): R1 }; trait B { def f(): R2 }; class C extends A with B { override def f() = null }
object Main { def main(args: Array[String]): Unit = { val c = new C; val a: R1 = c.f(); val b: R2 = c.f(); println(a); println(b) } }
