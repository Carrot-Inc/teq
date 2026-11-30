package accessors.qualified

trait A { def f(): String = "A" }
trait B extends A {
  override def f(): String = "B>" + super.f()
}
trait T extends B {
  override def f(): String = "T>" + super[B].f()
}
