package accessors.valueclass

class V(val x: Int) extends AnyVal
trait Base { def f(x: V): String = "Base" }
trait Mid extends Base { override def f(x: V): String = "Mid" }
trait T extends Base { override def f(x: V): String = "T>" + super.f(x) }
