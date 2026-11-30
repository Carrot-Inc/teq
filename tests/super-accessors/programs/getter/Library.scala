package accessors.getter

trait Base { def f(x: String = "Base"): String = x }
trait Mid extends Base {
  override def f(x: String = "Mid"): String = x
}
trait Calls extends Base {
  override def f(x: String): String = "Calls>" + super.f()
}
