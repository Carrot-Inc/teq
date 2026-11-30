package accessors.deep

abstract class A { def f(): String = "A" }
abstract class B extends A
abstract class D extends B
trait T extends D {
  override def f(): String = "T>" + super.f()
}
