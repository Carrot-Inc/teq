package accessors.stack

trait Base { def f(): String }
trait One extends Base {
  abstract override def f(): String = "One>" + super.f()
}
trait Two extends Base {
  abstract override def f(): String = "Two>" + super.f()
}
trait Three extends Base {
  abstract override def f(): String = "Three>" + super.f()
}
class Parent extends Base { def f(): String = "Base" }
