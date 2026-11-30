package accessors.getter_abstract

trait Base { def f(x: String = "Base"): String }
class Impl extends Base { def f(x: String): String = x }
trait Mid extends Base {
  override def f(x: String = "Mid"): String
}
trait Calls extends Base {
  abstract override def f(x: String): String = "Calls>" + super.f()
}
